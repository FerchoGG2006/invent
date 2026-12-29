"""
Verificador ligero de actualizaciones para Ronda.
Solo consulta version.json en segundo plano y devuelve la información a la UI
(sin depender de tkinter y sin descargas silenciosas en %TEMP%).
"""
import json
import urllib.request

VERSION_URL = "https://raw.githubusercontent.com/FerchoGG2006/invent/main/version.json"
RELEASES_URL = "https://github.com/FerchoGG2006/invent/releases/latest"
APP_VERSION = "2.2.0"


def _parse_version(ver_str):
    try:
        return tuple(int(p) for p in str(ver_str).strip().lstrip("vV").split("."))
    except ValueError:
        return (0,)


def aplicar_actualizacion_pendiente():
    """Compatibilidad de arranque: las actualizaciones ahora usan el instalador oficial."""
    return False


def consultar_actualizacion():
    """Consulta version.json sin lanzar excepciones. Retorna dict listo para JSON."""
    try:
        req = urllib.request.Request(VERSION_URL, headers={"User-Agent": f"RondaDesktop/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode("utf-8"))

        remote_version = str(data.get("version", APP_VERSION)).strip()
        mensaje = str(data.get("mensaje_global", "")).strip()
        download_url = str(data.get("release_url") or RELEASES_URL).strip()
        update_available = _parse_version(remote_version) > _parse_version(APP_VERSION)
        return {
            "ok": True,
            "current_version": APP_VERSION,
            "remote_version": remote_version,
            "update_available": update_available,
            "url": download_url,
            "mensaje": mensaje,
        }
    except Exception:
        return {
            "ok": False,
            "current_version": APP_VERSION,
            "remote_version": APP_VERSION,
            "update_available": False,
            "url": RELEASES_URL,
            "mensaje": "",
        }
