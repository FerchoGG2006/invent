"""
Actualizador oficial de Ronda (.exe):
- Consulta version.json en GitHub sin bloquear el arranque.
- Descarga el instalador directamente dentro de la app (%APPDATA%\\Ronda\\update\\Ronda_Setup_latest.exe),
  sobrescribiendo siempre el mismo archivo (sin llenar la carpeta Descargas ni el disco).
- Verifica dominio HTTPS oficial, cabecera PE ('MZ'), tamaño y digest SHA-256 (cuando la API de GitHub lo provee).
- Lanza el instalador en modo /SILENT para actualizar in-place y relanzar Ronda automáticamente.
- Al iniciar una nueva versión, limpia automáticamente la carpeta temporal update/.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request

VERSION_URL = "https://raw.githubusercontent.com/FerchoGG2006/invent/main/version.json"
RELEASES_URL = "https://github.com/FerchoGG2006/invent/releases/latest"
RELEASE_API_TAG_URL = "https://api.github.com/repos/FerchoGG2006/invent/releases/tags/v{ver}"
ALLOWED_DOWNLOAD_PREFIX = "https://github.com/FerchoGG2006/invent/releases/download/"
APP_VERSION = "2.8.0"
MAX_INSTALLER_BYTES = 120 * 1024 * 1024  # 120 MB
MIN_INSTALLER_BYTES = 1 * 1024 * 1024    # 1 MB

_LOCK = threading.Lock()
_PROGRESS = {
    "status": "idle",       # idle | downloading | verifying | ready | installing | error
    "percent": 0,
    "downloaded_bytes": 0,
    "total_bytes": 0,
    "version": "",
    "file_path": "",
    "error": "",
}


def _parse_version(ver_str):
    try:
        return tuple(int(p) for p in str(ver_str).strip().lstrip("vV").split("."))
    except ValueError:
        return (0,)


def _get_data_dir():
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA")
        if appdata:
            legacy_dir = os.path.join(appdata, "InventarioPOS")
            ronda_dir = os.path.join(appdata, "Ronda")
            return legacy_dir if (os.path.exists(legacy_dir) and not os.path.exists(ronda_dir)) else ronda_dir
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_update_dir():
    return os.path.join(_get_data_dir(), "update")


def limpiar_instaladores_descargados():
    """Elimina cualquier instalador temporal ya aplicado para no acumular peso en disco."""
    with _LOCK:
        if _PROGRESS["status"] in ("downloading", "verifying", "installing"):
            return
    udir = get_update_dir()
    if os.path.isdir(udir):
        shutil.rmtree(udir, ignore_errors=True)


def aplicar_actualizacion_pendiente():
    """Compatibilidad de arranque: las descargas ahora se gestionan en-app con limpiar_instaladores_descargados()."""
    limpiar_instaladores_descargados()
    return False


def _is_safe_download_url(url):
    u = str(url or "").strip()
    return u.startswith(ALLOWED_DOWNLOAD_PREFIX) and u.lower().endswith(".exe")


def _default_download_url(remote_version):
    ver = str(remote_version or "").strip().lstrip("vV")
    return f"{ALLOWED_DOWNLOAD_PREFIX}v{ver}/Ronda_Setup_{ver}.exe"


def _set_progress(**kwargs):
    with _LOCK:
        _PROGRESS.update(kwargs)


def obtener_progreso_actualizacion():
    with _LOCK:
        return dict(_PROGRESS)


def consultar_actualizacion():
    """Consulta version.json sin lanzar excepciones. Retorna dict listo para JSON."""
    try:
        req = urllib.request.Request(
            VERSION_URL,
            headers={"User-Agent": f"RondaDesktop/{APP_VERSION}", "Cache-Control": "no-cache"},
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode("utf-8"))

        remote_version = str(data.get("version", APP_VERSION)).strip()
        mensaje = str(data.get("mensaje_global", "")).strip()
        release_url = str(data.get("release_url") or RELEASES_URL).strip()
        cand_dl = str(data.get("download_url") or "").strip()
        download_url = cand_dl if _is_safe_download_url(cand_dl) else _default_download_url(remote_version)
        update_available = _parse_version(remote_version) > _parse_version(APP_VERSION)
        return {
            "ok": True,
            "current_version": APP_VERSION,
            "remote_version": remote_version,
            "update_available": update_available,
            "url": release_url,
            "download_url": download_url,
            "sha256": str(data.get("sha256") or "").strip().lower(),
            "mensaje": mensaje,
        }
    except Exception:
        return {
            "ok": False,
            "current_version": APP_VERSION,
            "remote_version": APP_VERSION,
            "update_available": False,
            "url": RELEASES_URL,
            "download_url": "",
            "sha256": "",
            "mensaje": "",
        }


def _fetch_release_asset_meta(remote_version):
    """Consulta metadatos (URL, tamaño, SHA-256) del instalador desde la API oficial de GitHub."""
    ver = str(remote_version or "").strip().lstrip("vV")
    api_url = RELEASE_API_TAG_URL.format(ver=ver)
    try:
        req = urllib.request.Request(
            api_url,
            headers={
                "User-Agent": f"RondaDesktop/{APP_VERSION}",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            rel = json.loads(resp.read().decode("utf-8"))
        for asset in (rel.get("assets") or []):
            name = str(asset.get("name") or "")
            if name.startswith("Ronda_Setup_") and name.lower().endswith(".exe"):
                dl = str(asset.get("browser_download_url") or "")
                digest = str(asset.get("digest") or "")
                sha = digest.split(":", 1)[1].strip().lower() if digest.lower().startswith("sha256:") else ""
                size = int(asset.get("size") or 0)
                if _is_safe_download_url(dl):
                    return dl, size, sha
    except Exception:
        pass
    return "", 0, ""


def _download_worker(info, update_dir=None, min_bytes=MIN_INSTALLER_BYTES, allowed_prefix=ALLOWED_DOWNLOAD_PREFIX):
    udir = update_dir or get_update_dir()
    remote_ver = str(info.get("remote_version") or "").strip()
    dl_url = str(info.get("download_url") or "").strip()
    expected_sha = str(info.get("sha256") or "").strip().lower()
    expected_size = 0

    try:
        # En producción (GitHub oficial), enriquecer con tamaño y digest SHA-256 de la API
        if allowed_prefix == ALLOWED_DOWNLOAD_PREFIX:
            api_dl, api_size, api_sha = _fetch_release_asset_meta(remote_ver)
            if api_dl:
                dl_url = api_dl
            if api_size > 0:
                expected_size = api_size
            if api_sha and not expected_sha:
                expected_sha = api_sha

        if not (dl_url.startswith(allowed_prefix) and dl_url.lower().endswith(".exe")):
            _set_progress(status="error", error="URL de descarga oficial no válida.")
            return

        os.makedirs(udir, exist_ok=True)
        final_path = os.path.join(udir, "Ronda_Setup_latest.exe")
        tmp_path = final_path + ".tmp"
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

        req = urllib.request.Request(dl_url, headers={"User-Agent": f"RondaDesktop/{APP_VERSION}"})
        hasher = hashlib.sha256()
        downloaded = 0
        with urllib.request.urlopen(req, timeout=20) as resp:
            hdr_len = int(resp.headers.get("Content-Length") or 0)
            total = hdr_len or expected_size
            _set_progress(status="downloading", percent=0, downloaded_bytes=0, total_bytes=total, version=remote_ver, error="")
            with open(tmp_path, "wb") as out:
                while True:
                    chunk = resp.read(64 * 1024)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > MAX_INSTALLER_BYTES:
                        raise ValueError("El instalador supera el tamaño máximo permitido.")
                    out.write(chunk)
                    hasher.update(chunk)
                    pct = min(99, int(downloaded * 100 / total)) if total > 0 else 0
                    _set_progress(percent=pct, downloaded_bytes=downloaded, total_bytes=total)

        _set_progress(status="verifying", percent=99, downloaded_bytes=downloaded)
        if downloaded < min_bytes:
            raise ValueError("La descarga quedó incompleta.")

        # Validar cabecera PE de ejecutable Windows ('MZ')
        with open(tmp_path, "rb") as chk:
            magic = chk.read(2)
        if magic != b"MZ":
            raise ValueError("El archivo descargado no es un instalador de Windows válido.")

        actual_sha = hasher.hexdigest().lower()
        if expected_sha and actual_sha != expected_sha:
            raise ValueError("La verificación de integridad (SHA-256) no coincidió.")

        os.replace(tmp_path, final_path)
        _set_progress(status="ready", percent=100, downloaded_bytes=downloaded, total_bytes=downloaded, file_path=final_path, error="")
    except Exception as exc:
        try:
            tmp_p = os.path.join(udir, "Ronda_Setup_latest.exe.tmp")
            if os.path.exists(tmp_p):
                os.remove(tmp_p)
        except OSError:
            pass
        _set_progress(status="error", error=f"No se pudo completar la descarga: {exc}")


def iniciar_descarga_actualizacion(info=None, update_dir=None, min_bytes=MIN_INSTALLER_BYTES, allowed_prefix=ALLOWED_DOWNLOAD_PREFIX):
    """Inicia la descarga silenciosa en segundo plano hacia %APPDATA%\\Ronda\\update\\Ronda_Setup_latest.exe."""
    with _LOCK:
        if _PROGRESS["status"] in ("downloading", "verifying"):
            return {"ok": True, "progress": dict(_PROGRESS), "ya_en_curso": True}
        if _PROGRESS["status"] == "ready" and os.path.isfile(_PROGRESS.get("file_path") or ""):
            if info is None or _PROGRESS.get("version") == info.get("remote_version"):
                return {"ok": True, "progress": dict(_PROGRESS), "ya_lista": True}

    upd = info if isinstance(info, dict) else consultar_actualizacion()
    if not upd.get("ok") and not info:
        return {"ok": False, "error": "No hay conexión para comprobar la actualización."}
    if not upd.get("update_available") and not info:
        return {"ok": False, "error": f"Ya tienes la versión más reciente (v{APP_VERSION})."}

    _set_progress(
        status="downloading",
        percent=0,
        downloaded_bytes=0,
        total_bytes=0,
        version=str(upd.get("remote_version") or ""),
        file_path="",
        error="",
    )
    t = threading.Thread(
        target=_download_worker,
        args=(upd, update_dir, min_bytes, allowed_prefix),
        daemon=True,
    )
    t.start()
    return {"ok": True, "progress": obtener_progreso_actualizacion()}


def ejecutar_instalador_actualizacion(close_window_cb=None):
    """Ejecuta el instalador verificado en modo /SILENT para actualizar in-place y relanzar Ronda."""
    with _LOCK:
        if _PROGRESS["status"] != "ready":
            return {"ok": False, "error": "La actualización aún no está lista para instalar."}
        exe_path = str(_PROGRESS.get("file_path") or "")
    if not exe_path or not os.path.isfile(exe_path):
        _set_progress(status="error", error="No se encontró el instalador descargado.")
        return {"ok": False, "error": "No se encontró el instalador descargado."}
    try:
        with open(exe_path, "rb") as chk:
            if chk.read(2) != b"MZ":
                raise ValueError("Instalador inválido.")
    except Exception as exc:
        _set_progress(status="error", error=str(exc))
        return {"ok": False, "error": f"Archivo de instalación inválido: {exc}"}

    if not sys.platform.startswith("win"):
        return {"ok": False, "error": "La instalación automática solo aplica en Windows."}

    try:
        _set_progress(status="installing", percent=100)
        subprocess.Popen(
            [exe_path, "/SILENT", "/CLOSEAPPLICATIONS", "/SUPPRESSMSGBOXES", "/NORESTART"],
            close_fds=True,
        )
        if callable(close_window_cb):
            threading.Timer(0.45, close_window_cb).start()
        return {"ok": True, "mensaje": "Instalando actualización… Ronda se abrirá automáticamente."}
    except Exception as exc:
        _set_progress(status="error", error=f"No se pudo iniciar el instalador: {exc}")
        return {"ok": False, "error": f"No se pudo iniciar el instalador: {exc}"}
