"""
Actualización silenciosa e in-place de la interfaz web (ui/*.html, *.css, *.js) para Ronda.
- Solo descarga archivos modificados (~5-40 KB) desde GitHub oficial.
- Verifica SHA-256, allowlist estricta y compatibilidad min_exe_version.
- Sobrescribe en el mismo directorio %APPDATA%\\Ronda\\ui_cache (sin acumular copias ni instaladores).
- Cero botones, cero popups, cero mensajes de "reiniciar" o "sincronizando".
- Si no hay internet o algo falla, sirve al instante los archivos incluidos dentro del .exe.
"""
import hashlib
import json
import os
import re
import shutil
import threading
import urllib.request

import database
from utils.updater import APP_VERSION

BASE_RAW_URL = "https://raw.githubusercontent.com/FerchoGG2006/invent/main"
MANIFEST_URL = f"{BASE_RAW_URL}/ui_manifest.json"
MAX_FILE_BYTES = 512 * 1024  # 512 KB máximo por archivo UI
_ALLOWED_REL_RE = re.compile(r"^ui/[A-Za-z0-9._-]+\.(html|css|js)$")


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


def get_cache_dir():
    data_dir = os.path.dirname(os.path.abspath(database.obtener_ruta_db()))
    return os.path.join(data_dir, "ui_cache")


def _cache_manifest_path(cache_dir=None):
    return os.path.join(cache_dir or get_cache_dir(), "ui_manifest.json")


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _is_valid_rel(rel_path):
    return bool(isinstance(rel_path, str) and _ALLOWED_REL_RE.fullmatch(rel_path) and ".." not in rel_path)


def _manifest_compatible(manifest, exe_version=APP_VERSION):
    if not isinstance(manifest, dict):
        return False
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        return False
    min_exe = manifest.get("min_exe_version") or "0.0.0"
    if parse_version(min_exe) > parse_version(exe_version):
        return False
    for rel, meta in files.items():
        if not _is_valid_rel(rel) or not isinstance(meta, dict):
            return False
        sha = str(meta.get("sha256") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            return False
    return True


def limpiar_cache_obsoleto(exe_version=APP_VERSION, cache_dir=None):
    """Elimina ui_cache si el .exe instalado ya es igual o más reciente o si está corrupto."""
    cdir = cache_dir or get_cache_dir()
    if not os.path.isdir(cdir):
        return
    m = _read_json(_cache_manifest_path(cdir))
    if not _manifest_compatible(m, exe_version):
        shutil.rmtree(cdir, ignore_errors=True)
        return
    cache_ver = parse_version(m.get("ui_version") or "0.0.0")
    if cache_ver < parse_version(exe_version):
        shutil.rmtree(cdir, ignore_errors=True)


def resolver_archivo_ui(rel_name, bundled_ui_dir, exe_version=APP_VERSION, cache_dir=None):
    """
    Devuelve la ruta absoluta al archivo UI más reciente válido:
    1) %APPDATA%\\Ronda\\ui_cache\\ui\\<rel_name> si existe y su SHA-256 coincide con el manifiesto cacheado válido.
    2) bundled_ui_dir/<rel_name> como respaldo offline inmediato.
    """
    clean_name = str(rel_name or "").lstrip("/").replace("\\", "/")
    rel_key = f"ui/{clean_name}"
    bundled_path = os.path.realpath(os.path.join(bundled_ui_dir, clean_name))
    bundled_base = os.path.realpath(bundled_ui_dir)
    if not (bundled_path == bundled_base or bundled_path.startswith(bundled_base + os.sep)):
        return None

    if _is_valid_rel(rel_key):
        cdir = cache_dir or get_cache_dir()
        m = _read_json(_cache_manifest_path(cdir))
        if _manifest_compatible(m, exe_version):
            cache_ver = parse_version(m.get("ui_version") or "0.0.0")
            if cache_ver >= parse_version(exe_version):
                meta = m["files"].get(rel_key)
                if meta:
                    cand = os.path.realpath(os.path.join(cdir, rel_key))
                    cbase = os.path.realpath(os.path.join(cdir, "ui"))
                    if cand.startswith(cbase + os.sep) and os.path.isfile(cand):
                        if _sha256_file(cand) == str(meta.get("sha256") or "").lower():
                            return cand

    return bundled_path if os.path.isfile(bundled_path) else None


def _http_get_bytes(url, timeout=1.8, max_bytes=MAX_FILE_BYTES):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"RondaDesktop/{APP_VERSION}",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Archivo remoto excede límite permitido.")
    return data


def sincronizar_ui_silencioso(
    bundled_ui_dir,
    manifest_url=MANIFEST_URL,
    base_url=BASE_RAW_URL,
    exe_version=APP_VERSION,
    cache_dir=None,
    timeout=1.8,
):
    """
    Descarga en sitio únicamente los archivos UI que cambiaron respecto al disco actual.
    Retorna (actualizado: bool, detalle: str). Nunca lanza excepciones.
    """
    cdir = cache_dir or get_cache_dir()
    try:
        raw_manifest = _http_get_bytes(manifest_url, timeout=timeout, max_bytes=64 * 1024)
        remote = json.loads(raw_manifest.decode("utf-8"))
        if not _manifest_compatible(remote, exe_version):
            return False, "manifest_incompatible"

        remote_ver = parse_version(remote.get("ui_version") or "0.0.0")
        local_ver = parse_version(exe_version)
        if remote_ver < local_ver:
            return False, "bundled_newer"

        files = remote["files"]
        ui_cache_sub = os.path.join(cdir, "ui")
        staged = []

        for rel, meta in files.items():
            expected_sha = str(meta["sha256"]).lower()
            cache_file = os.path.join(cdir, rel)
            bundled_file = os.path.join(bundled_ui_dir, os.path.basename(rel))
            current_sha = _sha256_file(cache_file) or _sha256_file(bundled_file)
            if current_sha == expected_sha:
                # Si ya coincide con el bundled y no existe copia en cache, no duplicamos en disco
                if os.path.isfile(cache_file) and _sha256_file(bundled_file) == expected_sha:
                    try:
                        os.remove(cache_file)
                    except OSError:
                        pass
                continue

            # Descargar solo el archivo que cambió
            file_url = f"{base_url.rstrip('/')}/{rel}"
            content = _http_get_bytes(file_url, timeout=max(timeout, 2.5), max_bytes=MAX_FILE_BYTES)
            if not content or _sha256_bytes(content) != expected_sha:
                return False, f"hash_mismatch:{rel}"
            staged.append((rel, content))

        if not staged:
            # Aún si todos coinciden con el bundled, mantener el caché limpio
            if os.path.isdir(ui_cache_sub):
                keep = set(os.path.basename(r) for r in files.keys())
                for name in os.listdir(ui_cache_sub):
                    if name not in keep:
                        try:
                            os.remove(os.path.join(ui_cache_sub, name))
                        except OSError:
                            pass
            return False, "up_to_date"

        os.makedirs(ui_cache_sub, exist_ok=True)
        for rel, content in staged:
            dest = os.path.join(cdir, rel)
            tmp = dest + ".tmp"
            with open(tmp, "wb") as f:
                f.write(content)
            os.replace(tmp, dest)

        # Limpiar archivos huérfanos en caché
        keep = set(os.path.basename(r) for r in files.keys())
        for name in os.listdir(ui_cache_sub):
            if name not in keep:
                try:
                    os.remove(os.path.join(ui_cache_sub, name))
                except OSError:
                    pass

        # Guardar manifiesto atómicamente solo cuando todos los archivos fueron verificados
        mpath = _cache_manifest_path(cdir)
        mtmp = mpath + ".tmp"
        with open(mtmp, "w", encoding="utf-8") as f:
            json.dump(remote, f, indent=2)
        os.replace(mtmp, mpath)
        return True, f"updated:{len(staged)}"
    except Exception:
        return False, "offline_or_skipped"


def actualizar_al_arrancar(bundled_ui_dir, max_wait=1.8):
    """
    Lanza la comprobación silenciosa con presupuesto máximo de espera (1.8s) antes de cargar la UI:
    - Con internet rápido: la actualización queda aplicada en ese mismo arranque sin botones ni reinicios.
    - Sin internet o red lenta: Ronda abre de inmediato con la UI local y termina en segundo plano.
    """
    limpiar_cache_obsoleto()
    t = threading.Thread(target=sincronizar_ui_silencioso, args=(bundled_ui_dir,), daemon=True)
    t.start()
    t.join(timeout=max_wait)
