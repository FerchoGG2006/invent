"""
Verificador ligero de actualizaciones para Ronda.
Solo consulta version.json en segundo plano y abre la página oficial de releases
si el usuario decide descargar una nueva versión (sin scripts .bat, sin PowerShell
y sin descargas silenciosas en %TEMP% que disparen falsos positivos de antivirus).
"""
import json
import threading
import urllib.request
import webbrowser
from tkinter import messagebox

VERSION_URL = "https://raw.githubusercontent.com/FerchoGG2006/invent/main/version.json"
RELEASES_URL = "https://github.com/FerchoGG2006/invent/releases/latest"
APP_VERSION = "1.4.0"


def _parse_version(ver_str):
    try:
        return tuple(int(p) for p in str(ver_str).strip().lstrip("vV").split("."))
    except ValueError:
        return (0,)


def aplicar_actualizacion_pendiente():
    """Compatibilidad de arranque: las actualizaciones ahora usan el instalador oficial."""
    return False


def buscar_actualizaciones(app):
    """Consulta version.json en segundo plano sin bloquear el arranque ni escribir archivos en TEMP."""
    def check():
        try:
            req = urllib.request.Request(VERSION_URL, headers={"User-Agent": "RondaDesktop/1.4"})
            with urllib.request.urlopen(req, timeout=5) as response:
                data = json.loads(response.read().decode("utf-8"))

            remote_version = str(data.get("version", APP_VERSION)).strip()
            mensaje = str(data.get("mensaje_global", "")).strip()
            download_url = str(data.get("release_url") or RELEASES_URL).strip()

            if mensaje:
                try:
                    app.root.after(1200, lambda m=mensaje: messagebox.showinfo("Notificación de Ronda", m))
                except Exception:
                    pass

            if _parse_version(remote_version) > _parse_version(APP_VERSION):
                def _avisar():
                    if messagebox.askyesno(
                        "Nueva versión de Ronda disponible",
                        f"Hay una nueva versión de Ronda disponible (v{remote_version}).\n\n"
                        "¿Deseas abrir la página de descarga oficial?",
                    ):
                        webbrowser.open(download_url)

                try:
                    app.root.after(1800, _avisar)
                except Exception:
                    pass
        except Exception:
            # Modo offline o sin acceso a GitHub: ignorar silenciosamente
            pass

    threading.Thread(target=check, daemon=True).start()
