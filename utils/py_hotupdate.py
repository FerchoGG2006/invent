"""
Actualización silenciosa e in-place del backend Python de Ronda (database.py, api_bridge.py, utils/*.py).
- Solo descarga archivos .py modificados (~2-110 KB) desde GitHub oficial antes de importar el backend.
- Verifica allowlist explícita, límite de tamaño, SHA-256, compilación de sintaxis y min_exe_version.
- Sobrescribe en %APPDATA%\\Ronda\\py_cache (sin acumular versiones ni instaladores en disco).
- No duplica archivos cuyo SHA-256 ya coincide con el incluido dentro del .exe.
- Incluye rollback automático anti-fallos: si un parche falla al importar o impide arrancar 2 veces,
  se desactiva, se agrega a lista negra local y Ronda arranca limpio con el backend del .exe.
- Nunca se actualiza a sí mismo ni a utils/updater.py (que mantiene APP_VERSION fijo del .exe).
"""
import hashlib
import importlib.abc
import importlib.util
import json
import os
import re
import shutil
import sys
import threading
import time
import urllib.request

BASE_RAW_URL = "https://raw.githubusercontent.com/FerchoGG2006/invent/main"
MANIFEST_URL = f"{BASE_RAW_URL}/py_manifest.json"
MAX_FILE_BYTES = 512 * 1024  # 512 KB máximo por archivo .py
MAX_MANIFEST_BYTES = 64 * 1024
MAX_BOOT_ATTEMPTS = 2

# Allowlist explícita: ruta relativa en el repo -> nombre de módulo importable en Python
ALLOWED_FILES = {
    "database.py": "database",
    "api_bridge.py": "api_bridge",
    "utils/branding.py": "utils.branding",
    "utils/fiscal.py": "utils.fiscal",
    "utils/licensing.py": "utils.licensing",
    "utils/network.py": "utils.network",
    "utils/pdf.py": "utils.pdf",
    "utils/pdf_export.py": "utils.pdf_export",
    "utils/printer.py": "utils.printer",
    "utils/sync.py": "utils.sync",
    "utils/panel.py": "utils.panel",
    "utils/tickets.py": "utils.tickets",
    "utils/ui_hotupdate.py": "utils.ui_hotupdate",
}

_COMMIT_LOCK = threading.Lock()

_STATE = {
    "active": False,
    "py_version": "",
    "modules": {},  # module_name -> abs_path en py_cache
    "finder": None,
    "cache_dir": None,
}


def parse_version(ver_str):
    try:
        return tuple(int(p) for p in str(ver_str).strip().lstrip("vV").split("."))
    except ValueError:
        return (0,)


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest().lower()


def _sha256_file(path):
    try:
        with open(path, "rb") as f:
            return _sha256_bytes(f.read())
    except OSError:
        return ""


def get_data_dir():
    """Replica la ruta de datos de Ronda sin importar database.py."""
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA")
        if appdata:
            legacy_dir = os.path.join(appdata, "InventarioPOS")
            ronda_dir = os.path.join(appdata, "Ronda")
            return legacy_dir if (os.path.exists(legacy_dir) and not os.path.exists(ronda_dir)) else ronda_dir
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_cache_dir():
    return os.path.join(get_data_dir(), "py_cache")


def _manifest_path(cache_dir):
    return os.path.join(cache_dir, "py_manifest.json")


def _boot_attempts_path(cache_dir):
    return os.path.join(cache_dir, ".boot_attempts")


def _blocked_path(cache_dir):
    # Guardado junto a py_cache para sobrevivir al borrado de py_cache tras un rollback
    parent = os.path.dirname(os.path.abspath(cache_dir))
    return os.path.join(parent, "py_cache_blocked.json")


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_json_atomic(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _log_note(cache_dir, msg):
    try:
        parent = os.path.dirname(os.path.abspath(cache_dir))
        os.makedirs(parent, exist_ok=True)
        with open(os.path.join(parent, "crash.log"), "a", encoding="utf-8") as f:
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] [py_hotupdate] {msg}\n")
    except Exception:
        pass


def _is_blacklisted(py_version, cache_dir):
    blocked = _read_json(_blocked_path(cache_dir))
    if not isinstance(blocked, dict):
        return False
    return str(py_version) in blocked


def _blacklist_version(py_version, reason, cache_dir):
    if not py_version:
        return
    bpath = _blocked_path(cache_dir)
    blocked = _read_json(bpath)
    if not isinstance(blocked, dict):
        blocked = {}
    blocked[str(py_version)] = {
        "reason": str(reason)[:300],
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        _write_json_atomic(bpath, blocked)
    except Exception:
        pass


def _manifest_compatible(manifest, exe_version):
    if not isinstance(manifest, dict):
        return False
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        return False
    min_exe = manifest.get("min_exe_version") or "0.0.0"
    if parse_version(min_exe) > parse_version(exe_version):
        return False
    if not str(manifest.get("py_version") or "").strip():
        return False
    for rel, meta in files.items():
        if rel not in ALLOWED_FILES or ".." in rel or not isinstance(meta, dict):
            return False
        sha = str(meta.get("sha256") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            return False
    return True


def _validate_python_source(raw_bytes, rel_path):
    try:
        src = raw_bytes.decode("utf-8")
        compile(src, f"<ronda_patch:{rel_path}>", "exec")
        return True
    except Exception:
        return False


def _http_get_bytes(url, timeout=2.0, max_bytes=MAX_FILE_BYTES, exe_version="0.0.0"):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"RondaDesktop/{exe_version}",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Archivo remoto excede límite permitido.")
    return data


def _cleanup_orphans(cache_dir, keep_rels):
    """Elimina archivos .py y directorios huérfanos dentro de py_cache sin tocar py_manifest.json."""
    if not os.path.isdir(cache_dir):
        return
    keep_abs = {os.path.realpath(os.path.join(cache_dir, rel)) for rel in keep_rels}
    keep_abs.add(os.path.realpath(_manifest_path(cache_dir)))
    keep_abs.add(os.path.realpath(_boot_attempts_path(cache_dir)))
    for root, dirs, files in os.walk(cache_dir, topdown=False):
        for fname in files:
            fpath = os.path.realpath(os.path.join(root, fname))
            if fpath not in keep_abs:
                try:
                    os.remove(fpath)
                except OSError:
                    pass
        for dname in dirs:
            dpath = os.path.join(root, dname)
            try:
                if not os.listdir(dpath):
                    os.rmdir(dpath)
            except OSError:
                pass


def limpiar_cache_obsoleto(exe_version, cache_dir=None):
    """Limpia py_cache si está corrupto, incompatible o si el .exe instalado ya es más reciente."""
    cdir = cache_dir or get_cache_dir()
    if not os.path.isdir(cdir):
        return
    m = _read_json(_manifest_path(cdir))
    if not _manifest_compatible(m, exe_version):
        shutil.rmtree(cdir, ignore_errors=True)
        return
    py_ver = str(m.get("py_version") or "0.0.0")
    if parse_version(py_ver) < parse_version(exe_version) or _is_blacklisted(py_ver, cdir):
        shutil.rmtree(cdir, ignore_errors=True)


def sincronizar_py_silencioso(
    bundled_root,
    exe_version,
    manifest_url=MANIFEST_URL,
    base_url=BASE_RAW_URL,
    cache_dir=None,
    timeout=2.0,
):
    """
    Descarga en sitio únicamente los archivos .py modificados respecto al disco actual.
    Retorna (actualizado: bool, detalle: str). Nunca lanza excepciones.
    """
    cdir = cache_dir or get_cache_dir()
    try:
        raw_manifest = _http_get_bytes(manifest_url, timeout=timeout, max_bytes=MAX_MANIFEST_BYTES, exe_version=exe_version)
        remote = json.loads(raw_manifest.decode("utf-8"))
        if not _manifest_compatible(remote, exe_version):
            return False, "manifest_incompatible"

        remote_ver_str = str(remote.get("py_version") or "0.0.0").strip()
        if parse_version(remote_ver_str) < parse_version(exe_version):
            return False, "bundled_newer"
        if _is_blacklisted(remote_ver_str, cdir):
            return False, f"blacklisted:{remote_ver_str}"

        files = remote["files"]
        staged = []
        active_rels = []

        for rel, meta in files.items():
            expected_sha = str(meta["sha256"]).lower()
            cache_file = os.path.join(cdir, rel)
            bundled_file = os.path.join(bundled_root, rel) if bundled_root else ""
            bundled_sha = _sha256_file(bundled_file) if bundled_file else ""
            cache_sha = _sha256_file(cache_file)

            if bundled_sha and bundled_sha == expected_sha:
                # Ya está idéntico dentro del .exe: borrar copia redundante en caché
                if os.path.isfile(cache_file):
                    try:
                        os.remove(cache_file)
                    except OSError:
                        pass
                continue

            active_rels.append(rel)
            if cache_sha == expected_sha:
                continue

            file_url = f"{base_url.rstrip('/')}/{rel}"
            content = _http_get_bytes(file_url, timeout=max(timeout, 3.0), max_bytes=MAX_FILE_BYTES, exe_version=exe_version)
            if not content or _sha256_bytes(content) != expected_sha:
                return False, f"hash_mismatch:{rel}"
            if not _validate_python_source(content, rel):
                return False, f"syntax_error:{rel}"
            staged.append((rel, content))

        if not staged:
            if not active_rels:
                # Todo coincide con el .exe instalado: no dejar caché innecesario
                if os.path.isdir(cdir):
                    shutil.rmtree(cdir, ignore_errors=True)
                return False, "up_to_date"
            # Si cambió solo el número de versión pero los archivos ya están válidos, refrescar manifiesto
            _cleanup_orphans(cdir, active_rels)
            prev = _read_json(_manifest_path(cdir))
            if not prev or prev.get("py_version") != remote_ver_str:
                _write_json_atomic(_manifest_path(cdir), remote)
                # Nueva versión verificada: reiniciar contador de intentos
                try:
                    if os.path.exists(_boot_attempts_path(cdir)):
                        os.remove(_boot_attempts_path(cdir))
                except OSError:
                    pass
                return True, f"manifest_updated:{remote_ver_str}"
            return False, "up_to_date"

        # Escribir archivos verificados atómicamente (protegido contra carrera con el arranque)
        with _COMMIT_LOCK:
            for rel, content in staged:
                dest = os.path.join(cdir, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                tmp = dest + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(content)
                os.replace(tmp, dest)

            _cleanup_orphans(cdir, active_rels)
            _write_json_atomic(_manifest_path(cdir), remote)
            try:
                if os.path.exists(_boot_attempts_path(cdir)):
                    os.remove(_boot_attempts_path(cdir))
            except OSError:
                pass
        return True, f"updated:{len(staged)}"
    except Exception:
        return False, "offline_or_skipped"


class _NoBytecodeOverlayLoader(importlib.abc.Loader):
    """Ejecuta el .py verificado en memoria sin escribir carpetas __pycache__ en disco."""

    def __init__(self, fullname, path):
        self.fullname = fullname
        self.path = path

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        with open(self.path, "rb") as f:
            raw = f.read()
        code = compile(raw.decode("utf-8"), self.path, "exec")
        module.__file__ = self.path
        exec(code, module.__dict__)


class _RondaOverlayFinder(importlib.abc.MetaPathFinder):
    """Intercepta únicamente los módulos verificados de Ronda antes del FrozenImporter de PyInstaller."""

    def __init__(self, module_map):
        self.module_map = dict(module_map)

    def find_spec(self, fullname, path=None, target=None):
        fpath = self.module_map.get(fullname)
        if not fpath or not os.path.isfile(fpath):
            return None
        loader = _NoBytecodeOverlayLoader(fullname, fpath)
        return importlib.util.spec_from_file_location(fullname, fpath, loader=loader)


def _read_boot_attempts(cache_dir):
    try:
        with open(_boot_attempts_path(cache_dir), "r", encoding="utf-8") as f:
            return int(f.read().strip() or "0")
    except Exception:
        return 0


def _write_boot_attempts(cache_dir, count):
    try:
        os.makedirs(cache_dir, exist_ok=True)
        with open(_boot_attempts_path(cache_dir), "w", encoding="utf-8") as f:
            f.write(str(int(count)))
    except Exception:
        pass


def activar_overlay_desde_cache(exe_version, cache_dir=None):
    """
    Si existe un py_cache íntegro y compatible, instala el MetaPathFinder antes de importar
    database/api_bridge/utils.*. Retorna (activo: bool, py_version: str).
    """
    cdir = cache_dir or get_cache_dir()
    _STATE["cache_dir"] = cdir
    with _COMMIT_LOCK:
        m = _read_json(_manifest_path(cdir))
        if not _manifest_compatible(m, exe_version):
            return False, ""

        py_ver = str(m.get("py_version") or "0.0.0").strip()
        if parse_version(py_ver) < parse_version(exe_version) or _is_blacklisted(py_ver, cdir):
            shutil.rmtree(cdir, ignore_errors=True)
            return False, ""

        attempts = _read_boot_attempts(cdir)
        if attempts >= MAX_BOOT_ATTEMPTS:
            rollback_y_desactivar(
                reason=f"fallos_de_arranque_consecutivos={attempts}",
                cache_dir=cdir,
                py_version=py_ver,
            )
            return False, ""

        # Construir mapa solo de los archivos presentes en caché y con SHA-256 + sintaxis válidos
        cbase = os.path.realpath(cdir)
        mod_map = {}
        for rel, meta in m["files"].items():
            cand = os.path.realpath(os.path.join(cdir, rel))
            if not cand.startswith(cbase + os.sep) or not os.path.isfile(cand):
                continue
            expected_sha = str(meta["sha256"]).lower()
            try:
                with open(cand, "rb") as f:
                    raw = f.read(MAX_FILE_BYTES + 1)
            except OSError:
                rollback_y_desactivar(reason=f"lectura_fallida:{rel}", cache_dir=cdir, py_version=py_ver)
                return False, ""
            if len(raw) > MAX_FILE_BYTES or _sha256_bytes(raw) != expected_sha or not _validate_python_source(raw, rel):
                rollback_y_desactivar(reason=f"hash_o_sintaxis_invalida:{rel}", cache_dir=cdir, py_version=py_ver)
                return False, ""
            mod_map[ALLOWED_FILES[rel]] = cand

        if not mod_map:
            return False, ""

        # Incrementar contador antes de importar (marcar_arranque_ok() lo reinicia a 0)
        _write_boot_attempts(cdir, attempts + 1)

        # Remover finder previo si existiera y montar en posición 0 (antes de FrozenImporter)
        if _STATE["finder"] in sys.meta_path:
            sys.meta_path.remove(_STATE["finder"])
        finder = _RondaOverlayFinder(mod_map)
        sys.meta_path.insert(0, finder)
        _STATE["active"] = True
        _STATE["py_version"] = py_ver
        _STATE["modules"] = mod_map
        _STATE["finder"] = finder
        return True, py_ver


def rollback_y_desactivar(reason="", cache_dir=None, py_version=""):
    """Desactiva el overlay, purga sys.modules afectados, bloquea la versión rota y borra py_cache."""
    cdir = cache_dir or _STATE.get("cache_dir") or get_cache_dir()
    bad_ver = py_version or _STATE.get("py_version") or ""
    if not bad_ver:
        m = _read_json(_manifest_path(cdir))
        if isinstance(m, dict):
            bad_ver = str(m.get("py_version") or "")

    finder = _STATE.get("finder")
    if finder in sys.meta_path:
        sys.meta_path.remove(finder)

    utils_pkg = sys.modules.get("utils")
    for mod_name in list(ALLOWED_FILES.values()):
        if mod_name in sys.modules:
            del sys.modules[mod_name]
        if utils_pkg is not None and mod_name.startswith("utils."):
            attr = mod_name.split(".", 1)[1]
            if hasattr(utils_pkg, attr):
                try:
                    delattr(utils_pkg, attr)
                except Exception:
                    pass

    _STATE["active"] = False
    _STATE["py_version"] = ""
    _STATE["modules"] = {}
    _STATE["finder"] = None

    if bad_ver:
        _blacklist_version(bad_ver, reason or "rollback", cdir)
    _log_note(cdir, f"Rollback aplicado para v{bad_ver or '?'} ({reason}). Usando backend incluido en el .exe.")
    shutil.rmtree(cdir, ignore_errors=True)


def marcar_arranque_ok(cache_dir=None):
    """Reinicia el contador de intentos de arranque cuando el backend y la app ya iniciaron bien."""
    cdir = cache_dir or _STATE.get("cache_dir") or get_cache_dir()
    if _STATE.get("active") and os.path.isdir(cdir):
        _write_boot_attempts(cdir, 0)


def get_active_info():
    return {
        "active": bool(_STATE["active"]),
        "py_version": _STATE["py_version"],
        "modules": sorted(_STATE["modules"].keys()),
    }


def preparar_backend_al_arrancar(bundled_root, exe_version, max_wait=2.5, cache_dir=None):
    """
    Se ejecuta al inicio de app.py ANTES de importar database / api_bridge / utils.*:
    1) Limpia caché obsoleto o incompatible.
    2) Comprueba en segundo plano (máx. 2.5s) si hay .py actualizados.
       Si termina a tiempo, se activan en este mismo arranque; si no, abre de inmediato
       con lo local y el hilo termina en segundo plano para el próximo inicio.
    3) Activa el overlay verificado desde py_cache (snapshot inmutable para esta sesión).
    """
    cdir = cache_dir or get_cache_dir()
    limpiar_cache_obsoleto(exe_version, cache_dir=cdir)
    t = threading.Thread(
        target=sincronizar_py_silencioso,
        kwargs={
            "bundled_root": bundled_root,
            "exe_version": exe_version,
            "cache_dir": cdir,
            "timeout": min(max_wait, 2.0),
        },
        daemon=True,
    )
    t.start()
    t.join(timeout=max_wait)
    return activar_overlay_desde_cache(exe_version, cache_dir=cdir)
