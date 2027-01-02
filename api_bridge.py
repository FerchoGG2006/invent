"""
Puente Python <-> Edge WebView2 (pywebview) para Ronda v2.0.0.
- Servidor HTTP local loopback (127.0.0.1:0) para servir ui/, assets/ y fotos de productos de forma segura.
- RondaAPI: expone toda la lógica de negocio existente (database.py y utils/*) con control de roles en Python,
  protección anti doble cobro y validación estricta del Panel del Creador.
"""
import ctypes
import datetime
import hashlib
import http.server
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser

import database
from utils import branding, fiscal, licensing, network, pdf, printer, sync, tickets, updater


def _base_resource_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def _obtener_dir_datos():
    return os.path.dirname(os.path.abspath(database.obtener_ruta_db()))


def _obtener_dir_imagenes():
    d = os.path.join(_obtener_dir_datos(), "imagenes_productos")
    os.makedirs(d, exist_ok=True)
    return d


def _safe_float(val, default=0.0):
    try:
        if val is None or val == "":
            return default
        return float(val)
    except (ValueError, TypeError):
        return default


def _safe_int(val, default=0):
    try:
        if val is None or val == "":
            return default
        return int(round(float(val)))
    except (ValueError, TypeError):
        return default


def _is_safe_url(url):
    try:
        parsed = urllib.parse.urlparse(str(url or "").strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _product_img_url(pid, imagen_ruta="", nombre="", categoria="", es_combo=0):
    # Si el producto tiene foto real existente en disco, servimos via /product-img/<pid>?v=<mtime>
    if imagen_ruta and os.path.exists(imagen_ruta):
        try:
            ver = int(os.path.getmtime(imagen_ruta))
        except OSError:
            ver = 0
        return f"/product-img/{int(pid)}?v={ver}"
    resolved = branding.resolver_imagen_producto("", nombre, categoria, es_combo)
    base = os.path.basename(resolved or "generico.png")
    return f"/assets/products/{base}"


def _format_product_tuple(p, include_cost=False):
    # database.obtener_productos -> (id, codigo, nombre, categoria, precio_costo, precio_venta, stock, stock_minimo, margen_utilidad, unidad_medida, es_combo, imagen_ruta)
    pid, codigo, nombre, categoria, costo, venta, stock, stock_min, margen, unidad, es_combo, img = p
    nombre_limpio, presentacion = branding.separar_nombre_presentacion(nombre, unidad, es_combo)
    data = {
        "id": pid,
        "codigo": codigo or "",
        "nombre": nombre,
        "nombre_corto": nombre_limpio,
        "presentacion": presentacion,
        "categoria": categoria or "General",
        "precio_venta": float(venta or 0),
        "stock": int(stock or 0),
        "stock_minimo": int(stock_min or 0),
        "unidad_medida": unidad or "Unidad",
        "es_combo": int(es_combo or 0),
        "imagen_ruta": img or "",
        "imagen_url": _product_img_url(pid, img or "", nombre, categoria or "", int(es_combo or 0)),
    }
    if include_cost:
        data["precio_costo"] = float(costo or 0)
        data["margen_utilidad"] = float(margen or 0)
    return data


def _format_fast_product_tuple(p):
    # database.obtener_productos_rapidos -> (id, codigo, nombre, categoria, precio_venta, stock, es_combo, vendidos, imagen_ruta, unidad_medida, stock_minimo)
    pid, codigo, nombre, categoria, venta, stock, es_combo, vendidos, img, unidad, stock_min = p
    nombre_limpio, presentacion = branding.separar_nombre_presentacion(nombre, unidad, es_combo)
    return {
        "id": pid,
        "codigo": codigo or "",
        "nombre": nombre,
        "nombre_corto": nombre_limpio,
        "presentacion": presentacion,
        "categoria": categoria or "General",
        "precio_venta": float(venta or 0),
        "stock": int(stock or 0),
        "stock_minimo": int(stock_min or 0),
        "unidad_medida": unidad or "Unidad",
        "es_combo": int(es_combo or 0),
        "vendidos": int(vendidos or 0),
        "imagen_url": _product_img_url(pid, img or "", nombre, categoria or "", int(es_combo or 0)),
    }


def _safe_join(base_dir, rel_path):
    base_real = os.path.realpath(base_dir)
    clean_rel = rel_path.lstrip("/").replace("\\", "/")
    full_real = os.path.realpath(os.path.join(base_real, clean_rel))
    if full_real == base_real or full_real.startswith(base_real + os.sep):
        return full_real
    return None


def _build_http_handler():
    base_dir = _base_resource_dir()
    ui_dir = os.path.join(base_dir, "ui")
    assets_dir = os.path.join(base_dir, "assets")

    extra_mimes = {
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".ico": "image/x-icon",
    }

    class RondaAssetHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            # Silenciar logs HTTP para evitar llenar stdout en app empaquetada
            pass

        def _send_file(self, path, cache_control="no-cache"):
            if not path or not os.path.isfile(path):
                self.send_error(404, "Not found")
                return
            ext = os.path.splitext(path)[1].lower()
            ctype = extra_mimes.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream"
            try:
                with open(path, "rb") as f:
                    data = f.read()
                if data.startswith(b"\x89PNG\r\n\x1a\n"):
                    ctype = "image/png"
                elif data.startswith(b"\xff\xd8\xff"):
                    ctype = "image/jpeg"
                elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
                    ctype = "image/webp"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", cache_control)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)
            except OSError:
                self.send_error(500, "Read error")

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            raw_path = urllib.parse.unquote(parsed.path or "/")

            if raw_path in ("/", "/index.html"):
                from utils import ui_hotupdate
                target = ui_hotupdate.resolver_archivo_ui("index.html", ui_dir)
                self._send_file(target, "no-store")
                return

            if raw_path.startswith("/ui/"):
                from utils import ui_hotupdate
                rel = raw_path[4:]
                target = ui_hotupdate.resolver_archivo_ui(rel, ui_dir)
                self._send_file(target, "no-store")
                return

            if raw_path.startswith("/assets/"):
                rel = raw_path[8:]
                target = _safe_join(assets_dir, rel)
                self._send_file(target, "public, max-age=3600")
                return

            m = re.fullmatch(r"/product-img/(\d+)", raw_path)
            if m:
                pid = int(m.group(1))
                prod = database.obtener_producto_por_id(pid)
                if not prod:
                    self._send_file(branding.obtener_ruta_asset(os.path.join("products", "generico.png")), "no-cache")
                    return
                # obtener_producto_por_id -> comprobar longitud para evitar IndexError
                img_ruta = ""
                nombre = ""
                cat = ""
                es_combo = 0
                try:
                    # SELECT id, codigo, nombre, categoria, precio_costo, precio_venta, stock, stock_minimo, imagen_ruta, unidad_medida, proveedor_id, margen_utilidad, es_combo
                    nombre = prod[2] if len(prod) > 2 else ""
                    cat = prod[3] if len(prod) > 3 else ""
                    img_ruta = prod[8] if len(prod) > 8 else ""
                    es_combo = prod[12] if len(prod) > 12 else 0
                except Exception:
                    pass
                resolved = branding.resolver_imagen_producto(img_ruta or "", nombre or "", cat or "", int(es_combo or 0))
                self._send_file(resolved, "no-cache")
                return

            # Fallback por si el HTML pide rutas relativas en raíz (/ronda.css, /app.js, /icons.js)
            if "/" not in raw_path.lstrip("/"):
                from utils import ui_hotupdate
                target = ui_hotupdate.resolver_archivo_ui(raw_path.lstrip("/"), ui_dir)
                if target and os.path.isfile(target):
                    self._send_file(target, "no-store")
                    return

            self.send_error(404, "Not found")

    return RondaAssetHandler


class LocalAssetServer:
    """Servidor HTTP local en hilo daemon ligado exclusivamente a 127.0.0.1."""

    def __init__(self):
        handler = _build_http_handler()
        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self._server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def start(self):
        self._thread.start()
        return self.base_url

    def stop(self):
        try:
            self._server.shutdown()
            self._server.server_close()
        except Exception:
            pass


_UPD_ALLOWED_PREFIX = "https://github.com/FerchoGG2006/invent/releases/download/"
_UPD_API_TAG_URL = "https://api.github.com/repos/FerchoGG2006/invent/releases/tags/v{ver}"
_UPD_MIN_BYTES = 1 * 1024 * 1024
_UPD_MAX_BYTES = 120 * 1024 * 1024
_UPD_LOCK = threading.Lock()
_UPD_PROGRESS = {
    "status": "idle",  # idle | downloading | verifying | ready | installing | error
    "percent": 0,
    "downloaded_bytes": 0,
    "total_bytes": 0,
    "version": "",
    "file_path": "",
    "error": "",
}


def _inapp_update_dir():
    return os.path.join(_obtener_dir_datos(), "update")


def _inapp_cleanup_update_dir():
    with _UPD_LOCK:
        if _UPD_PROGRESS["status"] in ("downloading", "verifying", "installing"):
            return
    udir = _inapp_update_dir()
    if os.path.isdir(udir):
        shutil.rmtree(udir, ignore_errors=True)


def _inapp_set_progress(**kwargs):
    with _UPD_LOCK:
        _UPD_PROGRESS.update(kwargs)


def _inapp_get_update_progress():
    with _UPD_LOCK:
        return dict(_UPD_PROGRESS)


def _inapp_fetch_asset_meta(remote_version):
    ver = str(remote_version or "").strip().lstrip("vV")
    try:
        req = urllib.request.Request(
            _UPD_API_TAG_URL.format(ver=ver),
            headers={"User-Agent": f"RondaDesktop/{updater.APP_VERSION}", "Accept": "application/vnd.github+json"},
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
                if dl.startswith(_UPD_ALLOWED_PREFIX) and dl.lower().endswith(".exe"):
                    return dl, size, sha
    except Exception:
        pass
    return "", 0, ""


def _inapp_download_worker(info, update_dir=None, min_bytes=_UPD_MIN_BYTES, allowed_prefix=_UPD_ALLOWED_PREFIX):
    udir = update_dir or _inapp_update_dir()
    remote_ver = str(info.get("remote_version") or "").strip().lstrip("vV")
    dl_url = str(info.get("download_url") or "").strip()
    if not dl_url and remote_ver and allowed_prefix == _UPD_ALLOWED_PREFIX:
        dl_url = f"{_UPD_ALLOWED_PREFIX}v{remote_ver}/Ronda_Setup_{remote_ver}.exe"
    expected_sha = str(info.get("sha256") or "").strip().lower()
    expected_size = 0

    try:
        if allowed_prefix == _UPD_ALLOWED_PREFIX:
            api_dl, api_size, api_sha = _inapp_fetch_asset_meta(remote_ver)
            if api_dl:
                dl_url = api_dl
            if api_size > 0:
                expected_size = api_size
            if api_sha and not expected_sha:
                expected_sha = api_sha

        if not (dl_url.startswith(allowed_prefix) and dl_url.lower().endswith(".exe")):
            _inapp_set_progress(status="error", error="URL de descarga oficial no válida.")
            return

        os.makedirs(udir, exist_ok=True)
        final_path = os.path.join(udir, "Ronda_Setup_latest.exe")
        tmp_path = final_path + ".tmp"
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

        req = urllib.request.Request(dl_url, headers={"User-Agent": f"RondaDesktop/{updater.APP_VERSION}"})
        hasher = hashlib.sha256()
        downloaded = 0
        with urllib.request.urlopen(req, timeout=25) as resp:
            total = int(resp.headers.get("Content-Length") or 0) or expected_size
            _inapp_set_progress(status="downloading", percent=0, downloaded_bytes=0, total_bytes=total, version=remote_ver, error="")
            with open(tmp_path, "wb") as out:
                while True:
                    chunk = resp.read(64 * 1024)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > _UPD_MAX_BYTES:
                        raise ValueError("El instalador supera el tamaño máximo permitido.")
                    out.write(chunk)
                    hasher.update(chunk)
                    pct = min(99, int(downloaded * 100 / total)) if total > 0 else 0
                    _inapp_set_progress(percent=pct, downloaded_bytes=downloaded, total_bytes=total)

        _inapp_set_progress(status="verifying", percent=99, downloaded_bytes=downloaded)
        if downloaded < min_bytes:
            raise ValueError("La descarga quedó incompleta.")
        with open(tmp_path, "rb") as chk:
            if chk.read(2) != b"MZ":
                raise ValueError("El archivo descargado no es un instalador de Windows válido.")
        if expected_sha and hasher.hexdigest().lower() != expected_sha:
            raise ValueError("La verificación de integridad (SHA-256) no coincidió.")

        os.replace(tmp_path, final_path)
        _inapp_set_progress(status="ready", percent=100, downloaded_bytes=downloaded, total_bytes=downloaded, file_path=final_path, error="")
    except Exception as exc:
        try:
            tmp_p = os.path.join(udir, "Ronda_Setup_latest.exe.tmp")
            if os.path.exists(tmp_p):
                os.remove(tmp_p)
        except OSError:
            pass
        _inapp_set_progress(status="error", error=f"No se pudo completar la descarga: {exc}")


def _inapp_start_update_download(info=None, update_dir=None, min_bytes=_UPD_MIN_BYTES, allowed_prefix=_UPD_ALLOWED_PREFIX):
    with _UPD_LOCK:
        if _UPD_PROGRESS["status"] in ("downloading", "verifying"):
            return {"ok": True, "progress": dict(_UPD_PROGRESS), "ya_en_curso": True}
        if _UPD_PROGRESS["status"] == "ready" and os.path.isfile(_UPD_PROGRESS.get("file_path") or ""):
            if info is None or _UPD_PROGRESS.get("version") == str(info.get("remote_version") or "").lstrip("vV"):
                return {"ok": True, "progress": dict(_UPD_PROGRESS), "ya_lista": True}

    upd = info if isinstance(info, dict) else updater.consultar_actualizacion()
    if not upd.get("ok") and not info:
        return {"ok": False, "error": "No hay conexión para comprobar la actualización."}
    if not upd.get("update_available") and not info:
        return {"ok": False, "error": f"Ya tienes la versión más reciente (v{updater.APP_VERSION})."}

    _inapp_set_progress(
        status="downloading",
        percent=0,
        downloaded_bytes=0,
        total_bytes=0,
        version=str(upd.get("remote_version") or "").lstrip("vV"),
        file_path="",
        error="",
    )
    threading.Thread(
        target=_inapp_download_worker,
        args=(upd, update_dir, min_bytes, allowed_prefix),
        daemon=True,
    ).start()
    return {"ok": True, "progress": _inapp_get_update_progress()}


def _inapp_install_update(close_window_cb=None):
    with _UPD_LOCK:
        if _UPD_PROGRESS["status"] != "ready":
            return {"ok": False, "error": "La actualización aún no está lista para instalar."}
        exe_path = str(_UPD_PROGRESS.get("file_path") or "")
    if not exe_path or not os.path.isfile(exe_path):
        _inapp_set_progress(status="error", error="No se encontró el instalador descargado.")
        return {"ok": False, "error": "No se encontró el instalador descargado."}
    try:
        with open(exe_path, "rb") as chk:
            if chk.read(2) != b"MZ":
                raise ValueError("Instalador inválido.")
    except Exception as exc:
        _inapp_set_progress(status="error", error=str(exc))
        return {"ok": False, "error": f"Archivo de instalación inválido: {exc}"}

    if not sys.platform.startswith("win"):
        return {"ok": False, "error": "La instalación automática solo aplica en Windows."}

    args_str = "/SILENT /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS /SUPPRESSMSGBOXES /NORESTART"
    try:
        _inapp_set_progress(status="installing", percent=100)
        try:
            subprocess.Popen(
                [exe_path, "/SILENT", "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS", "/SUPPRESSMSGBOXES", "/NORESTART"],
                close_fds=True,
            )
        except Exception:
            rc = ctypes.windll.shell32.ShellExecuteW(None, "open", exe_path, args_str, None, 1)
            if rc <= 32:
                raise RuntimeError(f"ShellExecuteW rc={rc}")
        if callable(close_window_cb):
            threading.Timer(0.45, close_window_cb).start()
        return {"ok": True, "mensaje": "Actualizando y reiniciando Ronda automáticamente…"}
    except Exception as exc:
        _inapp_set_progress(status="error", error=f"No se pudo iniciar la instalación: {exc}")
        return {"ok": False, "error": f"No se pudo iniciar la instalación: {exc}"}


class RondaAPI:
    """API JS expuesta a pywebview (window.pywebview.api.<metodo>)."""

    def __init__(self, window_ref=None):
        self._window_ref = window_ref
        self._current_user = None
        self._creator_unlocked = False
        self._checkout_lock = threading.Lock()
        self._online = True
        try:
            if os.path.abspath(database.DB_NAME) == os.path.abspath(database.obtener_ruta_db()):
                database.cargar_negocio_activo()
                database.init_db()
        except Exception:
            pass
        try:
            _inapp_cleanup_update_dir()
        except Exception:
            pass

    def attach_window(self, window):
        self._window_ref = window

    # ---- Helpers internos de sesión y roles ----
    def _cfg(self):
        return database.obtener_configuracion() or {}

    def _user_dict(self):
        if not self._current_user:
            return None
        u = self._current_user
        if isinstance(u, dict):
            return {
                "id": int(u["id"]),
                "nombre": u.get("nombre") or u["usuario"],
                "usuario": u["usuario"],
                "rol": u["rol"],
            }
        uid, nombre, usuario, rol = u[:4]
        return {
            "id": uid,
            "nombre": nombre or usuario,
            "usuario": usuario,
            "rol": rol,
        }

    def _es_admin(self):
        ud = self._user_dict()
        return bool(ud and ud["rol"] == "Administrador")

    def _usuario_id(self):
        ud = self._user_dict()
        return int(ud["id"]) if ud else 1

    def _require_login(self):
        if not self._current_user:
            return False, "Sesión no iniciada."
        return True, ""

    def _require_admin(self):
        ok, msg = self._require_login()
        if not ok:
            return False, msg
        if not self._es_admin():
            return False, "Acción permitida solo para Administrador."
        return True, ""

    def _normalize_theme(self, tema):
        t = str(tema or "").strip().lower()
        if t in ("dark", "oscuro", "noche"):
            return "dark"
        return "light"

    def _lic_dict(self):
        lic = dict(licensing.obtener_estado_licencia() or {})
        lic["acceso_permitido"] = bool(lic.get("permitido", lic.get("acceso_permitido", False)))
        lic["fecha_vence"] = lic.get("vence") or lic.get("fecha_vence") or ""
        return lic

    def _public_config(self):
        cfg = self._cfg()
        return {
            "nombre_empresa": cfg.get("nombre_empresa") or "Mi Estanco",
            "propietario": cfg.get("propietario") or "",
            "telefono": cfg.get("telefono") or "",
            "direccion": cfg.get("direccion") or "",
            "mensaje_ticket": cfg.get("mensaje_ticket") or "¡Gracias por su compra!",
            "impresora_ticket": cfg.get("impresora_ticket") or "",
            "pais_operacion": cfg.get("pais_operacion") or "Colombia",
            "tema": self._normalize_theme(cfg.get("tema") or "Light"),
            "whatsapp_dueno": cfg.get("whatsapp_dueno") or "",
            "propina_porcentaje": float(cfg.get("propina_porcentaje") if cfg.get("propina_porcentaje") is not None else 10.0),
            "tipo_negocio": cfg.get("tipo_negocio") or "Estanco / Resto-bar",
            "supabase_configurado": bool(cfg.get("supabase_url") and cfg.get("supabase_key")),
            "label_id_fiscal": fiscal.obtener_label_id_fiscal(cfg.get("pais_operacion") or "Colombia"),
            "label_id_corto": fiscal.obtener_label_id_corto(cfg.get("pais_operacion") or "Colombia"),
        }

    # ---- Bootstrap, Auth, Licencia y Tema ----
    def bootstrap(self):
        cfg = self._public_config()
        lic = self._lic_dict()
        rec = licensing.cargar_credenciales_recordadas() or {}
        u_rec = rec.get("usuario", "") if isinstance(rec, dict) else ""
        p_rec = rec.get("clave", "") if isinstance(rec, dict) else ""
        user_count = database.obtener_cantidad_usuarios()
        return {
            "ok": True,
            "version": updater.APP_VERSION,
            "config": cfg,
            "licencia": lic,
            "has_users": user_count > 0,
            "remembered": {"usuario": u_rec or "", "has_password": bool(p_rec), "clave": p_rec or ""},
            "vendor_whatsapp": licensing.formatear_whatsapp_vendedor(),
            "user": self._user_dict(),
            "metodos_pago": list(database.METODOS_PAGO),
            "metodos_individuales": list(database.METODOS_PAGO_INDIVIDUALES),
            "sync": self.get_sync_status(),
            "alertas_stock": int(database.obtener_alertas_stock() or 0),
        }

    def check_network(self):
        online = network.verificar_conexion_internet()
        self._online = online
        return {"ok": True, "online": online}

    def check_updates(self):
        return updater.consultar_actualizacion()

    def _close_window_safe(self):
        win = self._window_ref
        if win is None:
            return
        try:
            win.destroy()
        except Exception:
            pass

    def start_update_download(self):
        return _inapp_start_update_download()

    def get_update_progress(self):
        return {"ok": True, **_inapp_get_update_progress()}

    def install_update(self):
        return _inapp_install_update(close_window_cb=self._close_window_safe)

    def panel_movil(self, accion="estado"):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        from utils import panel
        ruta, usuario = database.DB_NAME, self._usuario_id()
        try:
            result = panel.update(accion)
            if not self._es_admin() or self._usuario_id()!=usuario or database.DB_NAME!=ruta:
                return {"ok": False, "error": "La sesión cambió. Abre el panel de nuevo."}
            return result
        except Exception:
            return {"ok": False, "error": "No se pudo preparar el panel. Revisa la conexión y el perfil de Windows."}

    def ventas_remotas(self, accion="estado", datos=None):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        from utils import panel
        ruta, usuario = database.DB_NAME, self._usuario_id()
        try:
            result = panel.sales(ruta, usuario, accion, datos or {})
            if not self._es_admin() or self._usuario_id() != usuario or database.DB_NAME != ruta:
                return {"ok": False, "error": "Cambió la sesión."}
            return result
        except Exception:
            return {"ok": False, "error": "No se pudo confirmar la conexión. Revisa internet e inténtalo de nuevo."}

    def get_sync_status(self):
        return sync.obtener_estado_sesion_supabase()

    def set_theme(self, tema):
        norm = self._normalize_theme(tema)
        db_val = "Dark" if norm == "dark" else "Light"
        cfg = self._cfg()
        database.guardar_configuracion(
            cfg.get("nombre_empresa") or "Mi Estanco",
            cfg.get("propietario") or "",
            cfg.get("telefono") or "",
            cfg.get("direccion") or "",
            cfg.get("mensaje_ticket") or "¡Gracias por su compra!",
            cfg.get("impresora_ticket") or "",
            cfg.get("pais_operacion") or "Colombia",
            cfg.get("supabase_url") or "",
            cfg.get("supabase_key") or "",
            db_val,
            cfg.get("whatsapp_dueno") or "",
            float(cfg.get("propina_porcentaje") if cfg.get("propina_porcentaje") is not None else 10.0),
            cfg.get("tipo_negocio") or "Estanco / Resto-bar",
        )
        return {"ok": True, "tema": norm}

    def _activar_licencia_desde_nube(self, neg):
        estado_raw = str((neg or {}).get("lic_estado") or "Activa").strip().lower()
        plan = str((neg or {}).get("lic_plan") or "Anual").strip()
        vence = str((neg or {}).get("lic_vence") or "").strip()
        if (neg or {}).get("activo") is False or estado_raw == "suspendida":
            return False, f"Tu negocio está suspendido. Escríbenos por WhatsApp al {licensing.formatear_whatsapp_vendedor()}."
        if estado_raw == "vencida":
            return False, f"Tu licencia está vencida. Escríbenos por WhatsApp al {licensing.formatear_whatsapp_vendedor()}."
        if vence:
            try:
                if datetime.date.fromisoformat(vence) < datetime.date.today():
                    licensing.guardar_licencia_manual("VENCIDA", plan, vence)
                    return False, f"Tu licencia venció el {vence}. Escríbenos por WhatsApp para renovar."
            except ValueError:
                pass
        lic_estado = "PRUEBA" if estado_raw == "prueba" else "ACTIVA"
        licensing.guardar_licencia_manual(lic_estado, plan, vence)
        return True, ""

    def login(self, usuario, clave, recordar=False):
        u = str(usuario or "").strip()
        p = str(clave or "")
        if not u or not p:
            return {"ok": False, "error": "Ingresa usuario o correo y contraseña."}

        # Login nube automático para credenciales de correo (cliente en PC nuevo o con internet)
        if "@" in u:
            cfg_cur = self._cfg()
            res_cloud = sync.autenticar_login_nube(u, p, cfg_cur)
            if res_cloud.get("ok"):
                neg = res_cloud.get("negocio")
                perfil = res_cloud.get("perfil") or {}
                if not neg:
                    sync.guardar_sesion_nube_autenticada(res_cloud)
                    if res_cloud.get("is_creator"):
                        return {
                            "ok": False,
                            "error": "Sesión Creador conectada. Abre el Panel Maestro del Creador (clic en el logo 5 veces) para crear tu primer negocio y acceso.",
                        }
                    return {
                        "ok": False,
                        "error": "Tu correo aún no está asignado a ningún negocio activo.",
                    }

                ok_lic, err_lic = self._activar_licencia_desde_nube(neg)
                if not ok_lic:
                    return {"ok": False, "error": err_lic}

                ok_neg, neg_local = database.asegurar_negocio_nube_local(
                    slug=neg.get("slug") or neg.get("nombre") or "negocio-nube",
                    nombre=neg.get("nombre") or "Mi Negocio",
                    tipo_negocio=neg.get("tipo_negocio") or "Estanco / Resto-bar",
                    whatsapp_dueno=neg.get("whatsapp_dueno") or "",
                )
                if not ok_neg:
                    return {"ok": False, "error": "No se pudo preparar la base de datos local del negocio."}

                # Re-aplicar licencia en la BD del negocio recién seleccionada y guardar config nube
                self._activar_licencia_desde_nube(neg)
                cfg_n = self._cfg()
                sb_url, sb_key = sync.obtener_credenciales_supabase(cfg_cur)
                database.guardar_configuracion(
                    neg.get("nombre") or cfg_n.get("nombre_empresa") or "Mi Estanco",
                    cfg_n.get("propietario") or "",
                    cfg_n.get("telefono") or "",
                    cfg_n.get("direccion") or "",
                    cfg_n.get("mensaje_ticket") or "¡Gracias por su compra!",
                    cfg_n.get("impresora_ticket") or "",
                    cfg_n.get("pais_operacion") or "Colombia",
                    sb_url,
                    sb_key,
                    cfg_n.get("tema") or "Light",
                    neg.get("whatsapp_dueno") or cfg_n.get("whatsapp_dueno") or "",
                    float(cfg_n.get("propina_porcentaje") if cfg_n.get("propina_porcentaje") is not None else 10.0),
                    neg.get("tipo_negocio") or cfg_n.get("tipo_negocio") or "Estanco / Resto-bar",
                )
                sync.guardar_sesion_nube_autenticada(res_cloud)
                rol_local = str(perfil.get("rol") or "Administrador")
                if rol_local == "Creador":
                    rol_local = "Administrador"
                user_row = database.upsert_usuario_nube(
                    res_cloud.get("email") or u,
                    p,
                    rol=rol_local,
                    nombre=str(perfil.get("nombre") or ""),
                )

                # Si este PC aún no tiene datos de este negocio, descargar automáticamente de Supabase
                n_prod, n_vent = database.contar_registros_operativos()
                pull_info = None
                if n_prod == 0 and n_vent == 0:
                    ok_pull, res_pull, _ = sync.descargar_datos_nube(
                        sb_url,
                        sb_key,
                        access_token=(res_cloud.get("auth_data") or {}).get("access_token"),
                        negocio_id=res_cloud.get("negocio_id"),
                    )
                    if ok_pull:
                        pull_info = res_pull

                self._current_user = user_row
                self._creator_unlocked = False
                if recordar:
                    licensing.guardar_credenciales_recordadas(u, p)
                else:
                    licensing.limpiar_credenciales_recordadas()
                return {
                    "ok": True,
                    "user": self._user_dict(),
                    "config": self._public_config(),
                    "licencia": self._lic_dict(),
                    "alertas_stock": int(database.obtener_alertas_stock() or 0),
                    "pulled": pull_info,
                    "switched_negocio": bool(neg_local.get("switched")),
                }

        # Fallback local (también cubre usuarios sin "@" o modo offline sin internet)
        lic = self._lic_dict()
        if not lic.get("acceso_permitido"):
            return {"ok": False, "error": lic.get("mensaje") or "Licencia inactiva. Ingresa con tu correo nube o activa tu local."}
        user_row = database.verificar_usuario(u, p)
        if not user_row and "@" in u:
            user_row = database.verificar_usuario(u.lower(), p)
        if not user_row:
            return {"ok": False, "error": "Usuario, correo o contraseña incorrectos."}
        self._current_user = user_row
        self._creator_unlocked = False
        if recordar:
            licensing.guardar_credenciales_recordadas(u, p)
        else:
            licensing.limpiar_credenciales_recordadas()
        return {
            "ok": True,
            "user": self._user_dict(),
            "config": self._public_config(),
            "licencia": self._lic_dict(),
            "alertas_stock": int(database.obtener_alertas_stock() or 0),
        }

    def logout(self):
        self._current_user = None
        self._creator_unlocked = False
        return {"ok": True}

    def activate_local(self, payload):
        p = payload or {}
        ok, msg = licensing.activar_local_con_codigo(
            str(p.get("codigo") or "").strip(),
            nombre_local=str(p.get("nombre_local") or "").strip(),
            tipo_negocio=str(p.get("tipo_negocio") or "Estanco / Resto-bar").strip(),
            whatsapp_dueno=str(p.get("whatsapp_dueno") or "").strip(),
            admin_usuario=str(p.get("admin_usuario") or "").strip(),
            admin_clave=str(p.get("admin_clave") or ""),
            cargar_catalogo=bool(p.get("cargar_catalogo", True)),
        )
        return {
            "ok": bool(ok),
            "mensaje": msg,
            "licencia": self._lic_dict(),
            "config": self._public_config(),
            "has_users": database.obtener_cantidad_usuarios() > 0,
        }

    def verify_admin_pin(self, clave):
        txt = str(clave or "")
        if not txt:
            return {"ok": False, "error": "Ingresa la clave del administrador."}
        with sqlite3.connect(database.DB_NAME) as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, nombre, usuario, rol, clave FROM usuarios WHERE rol = 'Administrador'")
            rows = cur.fetchall()
        hashed = database.hash_clave(txt)
        for uid, nombre, usuario, rol, stored in rows:
            if stored == hashed or stored == txt:
                return {"ok": True, "autorizado_por": nombre or usuario}
        return {"ok": False, "error": "Clave de administrador inválida."}

    def open_external(self, url):
        if not _is_safe_url(url):
            return {"ok": False, "error": "URL no permitida."}
        try:
            webbrowser.open(str(url).strip())
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_vendor_support(self, kind="access", username=""):
        if kind == "password":
            url = licensing.build_vendor_password_support_url(str(username or ""))
        else:
            url = licensing.build_vendor_access_request_url()
        if not url:
            return {"ok": False, "error": "WhatsApp de soporte no configurado."}
        return self.open_external(url)

    def open_whatsapp(self, telefono, texto):
        tel = str(telefono or "").strip()
        if not tel:
            return {"ok": False, "error": "No hay número de WhatsApp configurado."}
        ok = tickets.abrir_whatsapp(tel, str(texto or ""))
        return {"ok": bool(ok), "error": "" if ok else "Número de WhatsApp inválido."}

    # ---- Panel Oculto del Creador (protegido por PIN en Python) ----
    def creator_verify_pin(self, pin):
        if licensing.verificar_pin_maestro(str(pin or "").strip()):
            self._creator_unlocked = True
            return {"ok": True, "state": self._creator_state_dict()}
        self._creator_unlocked = False
        return {"ok": False, "error": "PIN maestro incorrecto."}

    def creator_lock(self):
        self._creator_unlocked = False
        return {"ok": True}

    def _require_creator(self):
        if not self._creator_unlocked:
            return False, "Panel del creador bloqueado. Ingresa el PIN maestro."
        return True, ""

    def _creator_state_dict(self):
        cfg = self._cfg()
        users = [
            {"id": u[0], "usuario": u[1], "rol": u[2], "nombre": u[3] or u[1]}
            for u in database.obtener_usuarios()
        ]
        return {
            "local_id": licensing.obtener_o_crear_local_id(),
            "licencia": self._lic_dict(),
            "vendor_whatsapp": licensing.obtener_whatsapp_vendedor(),
            "config": {
                "nombre_empresa": cfg.get("nombre_empresa") or "",
                "propietario": cfg.get("propietario") or "",
                "telefono": cfg.get("telefono") or "",
                "direccion": cfg.get("direccion") or "",
                "tipo_negocio": cfg.get("tipo_negocio") or "Estanco / Resto-bar",
                "whatsapp_dueno": cfg.get("whatsapp_dueno") or "",
                "supabase_url": sync.obtener_credenciales_supabase(cfg)[0],
                "supabase_key": sync.obtener_credenciales_supabase(cfg)[1],
            },
            "db_path": database.DB_NAME,
            "negocio_activo_id": database.obtener_negocio_activo_id(),
            "negocios": database.listar_negocios(),
            "supabase_sync": sync.obtener_estado_sesion_supabase(),
            "users": users,
        }

    def creator_get_state(self):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        return {"ok": True, "state": self._creator_state_dict()}

    def creator_list_negocios(self):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        return {"ok": True, "negocios": database.listar_negocios(), "activo_id": database.obtener_negocio_activo_id()}

    def creator_create_negocio(self, payload):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        activar = bool(p.get("activar_ahora", True))
        prev_user = self._current_user
        ok_n, msg_n, info = database.crear_negocio_local(
            nombre=str(p.get("nombre") or "").strip(),
            tipo_negocio=str(p.get("tipo_negocio") or "Estanco / Resto-bar").strip(),
            whatsapp_dueno=str(p.get("whatsapp_dueno") or "").strip(),
            admin_usuario=str(p.get("admin_usuario") or "").strip(),
            admin_clave=str(p.get("admin_clave") or ""),
            plan=str(p.get("plan") or "Anual").strip(),
            fecha_vence=str(p.get("fecha_vence") or "").strip(),
            plantilla_bar=bool(p.get("plantilla_bar", False)),
            activar_ahora=activar,
        )
        if not ok_n:
            return {"ok": False, "error": msg_n}
        boot = None
        if activar:
            self._current_user = None
            boot = self.bootstrap()
        else:
            self._current_user = prev_user
        return {"ok": True, "mensaje": msg_n, "negocio": info, "state": self._creator_state_dict(), "bootstrap": boot}

    def creator_switch_negocio(self, negocio_id):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        ok_s, msg_s, info = database.cambiar_negocio_activo(str(negocio_id or "").strip())
        if not ok_s:
            return {"ok": False, "error": msg_s}
        self._current_user = None
        return {"ok": True, "mensaje": msg_s, "negocio": info, "state": self._creator_state_dict(), "bootstrap": self.bootstrap()}

    def creator_export_negocio_db(self, negocio_id):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        nid = str(negocio_id or "").strip()
        default_name = f"ronda_{nid}_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.db"
        path = self._save_dialog("Exportar base de datos del negocio", default_name, ("Base SQLite (*.db)",))
        if not path:
            return {"ok": False, "cancelled": True}
        ok_e, msg_e = database.exportar_negocio_db(nid, path)
        return {"ok": bool(ok_e), "mensaje": msg_e if ok_e else "", "error": "" if ok_e else msg_e}

    def creator_delete_negocio(self, negocio_id):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        ok_d, msg_d = database.eliminar_negocio_local(str(negocio_id or "").strip())
        if not ok_d:
            return {"ok": False, "error": msg_d}
        return {"ok": True, "mensaje": msg_d, "state": self._creator_state_dict()}

    def creator_save_local_config(self, payload):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        cfg = self._cfg()
        nuevo_nom = str(p.get("nombre_empresa") or cfg.get("nombre_empresa") or "Mi Estanco").strip()
        database.guardar_configuracion(
            nuevo_nom,
            str(p.get("propietario") or cfg.get("propietario") or "").strip(),
            str(p.get("telefono") or cfg.get("telefono") or "").strip(),
            str(p.get("direccion") or cfg.get("direccion") or "").strip(),
            cfg.get("mensaje_ticket") or "¡Gracias por su compra!",
            cfg.get("impresora_ticket") or "",
            cfg.get("pais_operacion") or "Colombia",
            cfg.get("supabase_url") or "",
            cfg.get("supabase_key") or "",
            cfg.get("tema") or "Light",
            str(p.get("whatsapp_dueno") or cfg.get("whatsapp_dueno") or "").strip(),
            float(cfg.get("propina_porcentaje") if cfg.get("propina_porcentaje") is not None else 10.0),
            str(p.get("tipo_negocio") or cfg.get("tipo_negocio") or "Estanco / Resto-bar").strip(),
        )
        database.renombrar_negocio_en_registro(database.obtener_negocio_activo_id(), nuevo_nom)
        return {"ok": True, "mensaje": "Datos del local actualizados.", "config": self._public_config(), "state": self._creator_state_dict()}

    def creator_save_license(self, estado, plan, fecha_vence=""):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        licensing.guardar_licencia_manual(str(estado), str(plan), str(fecha_vence or "").strip())
        return {"ok": True, "mensaje": "Licencia guardada.", "licencia": self._lic_dict()}

    def creator_generate_code(self, plan="Anual", fecha_vence="", nombre_local=""):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        res = licensing.generar_codigo_activacion(str(plan), str(fecha_vence or "").strip() or None)
        if isinstance(res, (tuple, list)) and len(res) >= 2:
            code, vence = str(res[0]), str(res[1] or "")
        elif isinstance(res, dict):
            code = res.get("codigo", "")
            vence = res.get("fecha_vence", str(fecha_vence or ""))
        else:
            code, vence = str(res), str(fecha_vence or "")
        wa_url = licensing.build_activation_code_whatsapp_url(code, str(plan), vence, str(nombre_local or ""))
        return {"ok": True, "codigo": code, "fecha_vence": vence, "wa_url": wa_url}

    def creator_save_whatsapp(self, telefono):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        licensing.guardar_whatsapp_vendedor(str(telefono or "").strip())
        database.propagar_meta_negocios(licensing.META_VENDOR_WHATSAPP, licensing.obtener_whatsapp_vendedor())
        return {"ok": True, "mensaje": "WhatsApp de soporte guardado."}

    def creator_change_pin(self, nuevo_pin):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        pin = str(nuevo_pin or "").strip()
        if len(pin) < 4:
            return {"ok": False, "error": "El PIN debe tener al menos 4 caracteres."}
        licensing.cambiar_pin_maestro(pin)
        pin_hash = database.obtener_meta(licensing.META_MASTER_PIN_HASH, "")
        if pin_hash:
            database.propagar_meta_negocios(licensing.META_MASTER_PIN_HASH, pin_hash)
        return {"ok": True, "mensaje": "PIN maestro actualizado en todos los negocios."}

    def creator_create_user(self, usuario, clave, rol, nombre):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        res_u = database.crear_usuario(str(usuario).strip(), str(clave), str(rol), str(nombre).strip()); res_ok, res_msg = (res_u if isinstance(res_u, tuple) else (bool(res_u), "Usuario creado." if res_u else "El usuario ya existe o los datos son inválidos."))
        return {"ok": bool(res_ok), "mensaje": res_msg, "state": self._creator_state_dict()}

    def creator_reset_password(self, uid, nueva):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        if len(str(nueva or "")) < 4:
            return {"ok": False, "error": "La clave debe tener al menos 4 caracteres."}
        res_ok, res_msg = database.cambiar_clave_usuario(_safe_int(uid), str(nueva))
        return {"ok": bool(res_ok), "mensaje": res_msg}

    def creator_change_role(self, uid, rol):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        res_ok, res_msg = database.cambiar_rol_usuario(_safe_int(uid), str(rol))
        return {"ok": bool(res_ok), "mensaje": res_msg, "state": self._creator_state_dict()}

    def creator_delete_user(self, uid):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        res_ok, res_msg = database.eliminar_usuario(_safe_int(uid))
        return {"ok": bool(res_ok), "mensaje": res_msg, "state": self._creator_state_dict()}

    def creator_save_supabase(self, url, key):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        cfg = self._cfg()
        database.guardar_configuracion(
            cfg.get("nombre_empresa") or "Mi Estanco",
            cfg.get("propietario") or "",
            cfg.get("telefono") or "",
            cfg.get("direccion") or "",
            cfg.get("mensaje_ticket") or "¡Gracias por su compra!",
            cfg.get("impresora_ticket") or "",
            cfg.get("pais_operacion") or "Colombia",
            str(url or "").strip(),
            str(key or "").strip(),
            cfg.get("tema") or "Light",
            cfg.get("whatsapp_dueno") or "",
            float(cfg.get("propina_porcentaje") if cfg.get("propina_porcentaje") is not None else 10.0),
            cfg.get("tipo_negocio") or "Estanco / Resto-bar",
        )
        return {"ok": True, "mensaje": "Supabase actualizado."}

    def creator_test_supabase(self, url, key):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        ok_t, msg_t = sync.probar_conexion_supabase(str(url or "").strip(), str(key or "").strip())
        return {"ok": bool(ok_t), "mensaje": msg_t, "error": "" if ok_t else msg_t}

    def creator_supabase_sign_in(self, url, key, email, password):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        url_s = str(url or "").strip()
        key_s = str(key or "").strip()
        if url_s and key_s:
            self.creator_save_supabase(url_s, key_s)
        cfg = self._cfg()
        ok_s, msg_s = sync.iniciar_sesion_supabase(
            url_s or (cfg.get("supabase_url") or ""),
            key_s or (cfg.get("supabase_key") or ""),
            email,
            password,
        )
        return {
            "ok": bool(ok_s),
            "mensaje": msg_s,
            "error": "" if ok_s else msg_s,
            "state": self._creator_state_dict() if ok_s else None,
        }

    def creator_supabase_sign_out(self):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        sync.cerrar_sesion_supabase()
        sync.estado_sincronizacion = "Sesión nube requerida"
        sync.ultimo_error = ""
        return {"ok": True, "mensaje": "Sesión en Supabase cerrada.", "state": self._creator_state_dict()}

    def creator_supabase_list_negocios(self):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        cfg = self._cfg()
        ok_l, rows, err = sync.listar_negocios_nube(cfg.get("supabase_url") or "", cfg.get("supabase_key") or "")
        return {"ok": bool(ok_l), "negocios": rows, "error": err}

    def creator_supabase_create_negocio(self, payload):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        cfg = self._cfg()
        ok_c, created, err = sync.crear_negocio_nube(
            cfg.get("supabase_url") or "",
            cfg.get("supabase_key") or "",
            nombre=p.get("nombre") or "",
            tipo_negocio=p.get("tipo_negocio") or "Estanco / Resto-bar",
            whatsapp_dueno=p.get("whatsapp_dueno") or "",
            lic_plan=p.get("lic_plan") or "Anual",
            lic_vence=p.get("lic_vence") or "",
        )
        if not ok_c:
            return {"ok": False, "error": err}
        ok_l, rows, _ = sync.listar_negocios_nube(cfg.get("supabase_url") or "", cfg.get("supabase_key") or "")
        return {
            "ok": True,
            "mensaje": f"Negocio '{(created or {}).get('nombre', '')}' creado en Supabase.",
            "negocio": created,
            "negocios": rows if ok_l else ([created] if created else []),
        }

    def creator_supabase_provision(self, payload):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        cfg = self._cfg()
        url = cfg.get("supabase_url") or ""
        key = cfg.get("supabase_key") or ""
        ok_p, data, err = sync.provisionar_negocio_y_usuario_nube(
            url,
            key,
            email=p.get("email") or "",
            password=p.get("password") or "",
            rol=p.get("rol") or "Administrador",
            usuario=p.get("usuario") or "",
            nombre=p.get("nombre") or "",
            negocio_id=p.get("negocio_id") or "",
            negocio_nombre=p.get("negocio_nombre") or "",
            tipo_negocio=p.get("tipo_negocio") or "Estanco / Resto-bar",
            lic_plan=p.get("lic_plan") or "Anual",
            lic_vence=p.get("lic_vence") or "",
            whatsapp_dueno=p.get("whatsapp_dueno") or "",
        )
        if not ok_p:
            return {"ok": False, "error": err}
        ok_l, rows, _ = sync.listar_negocios_nube(url, key)
        ok_u, users, _ = sync.listar_usuarios_nube(url, key)
        return {
            "ok": True,
            "mensaje": (data or {}).get("mensaje") or "Negocio y credenciales creados en Supabase.",
            "negocio": (data or {}).get("negocio"),
            "perfil": (data or {}).get("perfil"),
            "user": (data or {}).get("user"),
            "negocios": rows if ok_l else [],
            "usuarios": users if ok_u else [],
        }

    def creator_supabase_list_usuarios(self, negocio_id=""):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        cfg = self._cfg()
        ok_u, rows, err = sync.listar_usuarios_nube(
            cfg.get("supabase_url") or "",
            cfg.get("supabase_key") or "",
            negocio_id=negocio_id or "",
        )
        return {"ok": bool(ok_u), "usuarios": rows, "error": err}

    def creator_supabase_upload_local(self, payload):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        local_id = str(p.get("local_id") or "").strip()
        if not local_id:
            return {"ok": False, "error": "Falta el identificador del negocio local."}

        entry, db_path = database.obtener_ruta_negocio_por_id(local_id)
        if not entry or not os.path.isfile(db_path):
            return {"ok": False, "error": "No se encontró la base de datos local de ese negocio."}

        cfg = self._cfg()
        url, key = sync.obtener_credenciales_supabase(cfg)
        access_token, err_auth = sync._obtener_token_valido(url, key)
        if not access_token:
            return {"ok": False, "error": err_auth or "Primero inicia sesión en 'Nube Supabase'."}

        datos = database.leer_datos_sync_de_db(db_path)
        local_cfg = datos.get("config") or {}
        local_meta = datos.get("meta") or {}

        neg_nombre = str(p.get("negocio_nombre") or local_cfg.get("nombre_empresa") or entry.get("nombre") or local_id).strip()
        tipo_neg = str(p.get("tipo_negocio") or local_cfg.get("tipo_negocio") or "Estanco / Resto-bar").strip()
        wa_dueno = str(p.get("whatsapp_dueno") or local_cfg.get("whatsapp_dueno") or "").strip()
        lic_plan = str(p.get("lic_plan") or local_meta.get("local.license_plan") or "Anual").strip()
        lic_vence = str(p.get("lic_vence") or local_meta.get("local.license_expires_at") or "").strip()

        target_neg_id = str(p.get("target_negocio_id") or "").strip()
        email_val = str(p.get("email") or "").strip().lower()
        pass_val = str(p.get("password") or "")
        rol_val = str(p.get("rol") or "Administrador").strip()
        nombre_u = str(p.get("nombre") or "").strip()

        if (email_val and not pass_val) or (pass_val and not email_val):
            return {"ok": False, "error": "Si deseas crear acceso al cliente, ingresa tanto el correo como la contraseña (mín. 6)."}
        if pass_val and len(pass_val) < 6:
            return {"ok": False, "error": "La contraseña del usuario nube debe tener al menos 6 caracteres."}

        cloud_neg = None
        cloud_user = None
        if target_neg_id:
            if email_val and pass_val:
                ok_p, data_p, err_p = sync.provisionar_negocio_y_usuario_nube(
                    url, key,
                    email=email_val,
                    password=pass_val,
                    rol=rol_val,
                    nombre=nombre_u,
                    negocio_id=target_neg_id,
                    negocio_nombre=neg_nombre,
                    tipo_negocio=tipo_neg,
                    lic_plan=lic_plan,
                    lic_vence=lic_vence,
                    whatsapp_dueno=wa_dueno,
                )
                if not ok_p:
                    return {"ok": False, "error": err_p}
                cloud_neg = (data_p or {}).get("negocio")
                cloud_user = (data_p or {}).get("user")
            cloud_neg_id = target_neg_id
        elif email_val and pass_val:
            ok_p, data_p, err_p = sync.provisionar_negocio_y_usuario_nube(
                url, key,
                email=email_val,
                password=pass_val,
                rol=rol_val,
                nombre=nombre_u,
                negocio_id="",
                negocio_nombre=neg_nombre,
                tipo_negocio=tipo_neg,
                lic_plan=lic_plan,
                lic_vence=lic_vence,
                whatsapp_dueno=wa_dueno,
            )
            if not ok_p:
                return {"ok": False, "error": err_p}
            cloud_neg = (data_p or {}).get("negocio") or {}
            cloud_user = (data_p or {}).get("user")
            cloud_neg_id = str(cloud_neg.get("id") or "").strip()
        else:
            ok_c, created, err_c = sync.crear_negocio_nube(
                url, key,
                nombre=neg_nombre,
                tipo_negocio=tipo_neg,
                whatsapp_dueno=wa_dueno,
                lic_plan=lic_plan,
                lic_vence=lic_vence,
            )
            if not ok_c:
                return {"ok": False, "error": err_c}
            cloud_neg = created or {}
            cloud_neg_id = str(cloud_neg.get("id") or "").strip()

        if not cloud_neg_id:
            return {"ok": False, "error": "No se pudo obtener el ID del negocio en Supabase."}

        ok_up, counts, err_up = sync.subir_datos_negocio_a_nube(
            url, key, cloud_neg_id, datos, access_token=access_token,
        )
        database.vincular_negocio_nube_en_db(
            db_path, cloud_neg_id, url, key, marcar_ventas_sincronizadas=ok_up,
        )

        ok_l, rows, _ = sync.listar_negocios_nube(url, key)
        ok_u, users, _ = sync.listar_usuarios_nube(url, key)
        resumen_txt = (
            f"{counts['productos']} prod., {counts['ventas']} ventas, "
            f"{counts['clientes']} clientes, {counts['turnos_caja']} turnos"
        )
        if not ok_up:
            return {
                "ok": False,
                "error": f"Negocio vinculado en Supabase ({cloud_neg_id[:8]}), pero hubo un error subiendo datos ({resumen_txt}): {err_up}",
                "negocio": cloud_neg or {"id": cloud_neg_id, "nombre": neg_nombre},
                "user": cloud_user,
                "counts": counts,
                "negocios": rows if ok_l else [],
                "usuarios": users if ok_u else [],
                "state": self._creator_state_dict(),
            }
        return {
            "ok": True,
            "mensaje": f"'{neg_nombre}' subido a Supabase ({resumen_txt}).",
            "negocio": cloud_neg or {"id": cloud_neg_id, "nombre": neg_nombre},
            "user": cloud_user,
            "counts": counts,
            "negocios": rows if ok_l else [],
            "usuarios": users if ok_u else [],
            "state": self._creator_state_dict(),
        }

    def creator_backup_db(self):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        return self._do_backup_db()

    def creator_reset_db(self):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        database.reiniciar_base_datos()
        database.init_db()
        return {"ok": True, "mensaje": "Base de datos reiniciada en blanco.", "state": self._creator_state_dict()}

    def creator_open_db_folder(self):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        folder = _obtener_dir_datos()
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)
            else:
                webbrowser.open("file://" + folder)
            return {"ok": True, "path": folder}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---- Catálogo y POS ----
    def get_pos_catalog(self):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        cats = [{"id": c[0], "nombre": c[1], "descripcion": c[2] or "", "color": c[3] or "#FFAD00", "orden": c[4] or 0} for c in database.obtener_categorias()]
        # Todos los productos vendibles (precio > 0; los de precio $0 se editan en Inventario antes de vender)
        raw_prods = [_format_product_tuple(p, include_cost=False) for p in database.obtener_productos("")]
        all_prods = [item for item in raw_prods if item["precio_venta"] > 0]
        ocultos_sin_precio = len(raw_prods) - len(all_prods)
        vendibles_ids = {item["id"] for item in all_prods}
        # Orden popular para la vista inicial
        fast_rows = database.obtener_productos_rapidos(None, 200)
        populares_ids = [r[0] for r in fast_rows if r[0] in vendibles_ids]
        vendidos_map = {r[0]: int(r[7] or 0) for r in fast_rows}
        bodega, disponibilidad = database.stock_pos()
        for item in all_prods:
            item["stock"] = disponibilidad.get(item["id"], 0)
            item["vendidos"] = vendidos_map.get(item["id"], 0)
        mesas = database.obtener_mesas("Todas")
        return {
            "ok": True,
            "categorias": cats,
            "productos": all_prods,
            "bodega": bodega,
            "populares_ids": populares_ids,
            "ocultos_sin_precio": ocultos_sin_precio,
            "mesas": mesas,
            "alertas_stock": int(database.obtener_alertas_stock() or 0),
        }

    def lookup_client(self, identificacion):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        c = database.buscar_cliente_por_identificacion(str(identificacion or "").strip())
        if not c:
            return {"ok": True, "cliente": None}
        return {
            "ok": True,
            "cliente": {
                "id": c[0],
                "nombre": c[1] or "",
                "identificacion": c[2] or "",
                "telefono": c[3] or "",
                "email": c[4] or "",
                "direccion": c[5] or "",
            },
        }

    def autocomplete_clients(self, texto):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        q = str(texto or "").strip()
        if len(q) < 1:
            return {"ok": True, "clientes": []}
        rows = database.buscar_clientes_autocompletar(q)
        return {"ok": True, "clientes": [{"nombre": r[0] or "", "identificacion": r[1] or ""} for r in rows]}

    def save_client(self, payload):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        nombre = str(p.get("nombre") or "").strip()
        if not nombre:
            return {"ok": False, "error": "Ingresa el nombre del cliente."}
        res = database.guardar_cliente(
            nombre,
            str(p.get("identificacion") or "").strip(),
            str(p.get("telefono") or "").strip(),
            str(p.get("email") or "").strip(),
            str(p.get("direccion") or "").strip(),
        )
        ok_s = res[0] if isinstance(res, tuple) else bool(res)
        msg_s = res[1] if isinstance(res, tuple) and len(res) > 1 else "Cliente guardado."
        return {"ok": bool(ok_s), "mensaje": msg_s}

    def checkout(self, payload):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        if not self._checkout_lock.acquire(blocking=False):
            return {"ok": False, "error": "Ya hay un cobro en proceso. Espera un momento."}
        try:
            p = payload or {}
            if p.get("cotizacion_id") is not None and not self._es_admin():
                return {"ok": False, "error": "Se requiere administrador."}
            items_in = p.get("items") or []
            if not items_in:
                return {"ok": False, "error": "El pedido está vacío."}

            carrito = []
            for it in items_in:
                qty = _safe_int(it.get("cantidad"), 0)
                if qty <= 0:
                    continue
                carrito.append({
                    "id": _safe_int(it.get("id")),
                    "codigo": str(it.get("codigo") or ""),
                    "nombre": str(it.get("nombre") or ""),
                    "precio": max(0.0, _safe_float(it.get("precio"), 0.0)),
                    "cantidad": qty,
                    "nota": str(it.get("nota") or "").strip(),
                })
            if not carrito:
                return {"ok": False, "error": "No hay productos con cantidad válida."}

            metodo = str(p.get("metodo_pago") or "Efectivo")
            descuento = max(0.0, _safe_float(p.get("descuento"), 0.0))
            propina = max(0.0, _safe_float(p.get("propina"), 0.0))
            valor_domicilio = max(0.0, _safe_float(p.get("valor_domicilio"), 0.0))
            es_cortesia = 1 if p.get("es_cortesia") else 0
            autorizado_por = str(p.get("autorizado_por") or "").strip()

            if es_cortesia and not self._es_admin():
                if not autorizado_por:
                    return {"ok": False, "error": "La cortesía requiere autorización de Administrador."}

            subtotal = sum(it["precio"] * it["cantidad"] for it in carrito)
            total_base = 0.0 if es_cortesia else max(0.0, subtotal - descuento) + propina + valor_domicilio

            cfg = self._cfg()
            pais = cfg.get("pais_operacion") or "Colombia"
            _neto, iva_calc, _tasa = fiscal.calcular_impuestos(0.0 if es_cortesia else max(0.0, subtotal - descuento), pais)
            cod_fiscal, qr_url = fiscal.generar_codigo_fiscal(pais, total_base)

            pagos_mixtos = []
            if metodo == "Mixto" and not es_cortesia:
                for pm in (p.get("pagos_mixtos") or []):
                    val = _safe_float(pm.get("monto"), 0.0)
                    if val > 0:
                        pagos_mixtos.append((str(pm.get("metodo")), val))
                suma_m = sum(v for _m, v in pagos_mixtos)
                if abs(suma_m - total_base) > 1.0:
                    return {"ok": False, "error": f"La suma de pagos mixtos (${suma_m:,.0f}) no coincide con el total (${total_base:,.0f})."}

            monto_recibido = max(0.0, _safe_float(p.get("monto_recibido"), 0.0))
            cambio = max(0.0, monto_recibido - total_base) if (metodo == "Efectivo" and monto_recibido > 0 and not es_cortesia) else 0.0

            cliente_nombre = str(p.get("cliente_nombre") or "").strip()
            cliente_id = str(p.get("cliente_identificacion") or "").strip()
            cliente_tel = str(p.get("cliente_telefono") or "").strip()

            if metodo == "Fiado" and not es_cortesia and not cliente_nombre:
                return {"ok": False, "error": "Para ventas a Fiado debes indicar el nombre del cliente."}

            mesa_nombre = str(p.get("mesa_nombre") or "").strip()
            tipo_servicio = str(p.get("tipo_servicio") or "Mostrador")
            domiciliario = str(p.get("domiciliario") or "").strip()
            direccion_dom = str(p.get("direccion_domicilio") or "").strip()

            exito, msg_db, res = database.procesar_venta_carrito(
                carrito,
                metodo_pago="Cortesía" if es_cortesia else metodo,
                descuento=0.0 if es_cortesia else descuento,
                propina=0.0 if es_cortesia else propina,
                pagos_mixtos=pagos_mixtos,
                cliente_nombre=cliente_nombre,
                cliente_identificacion=cliente_id,
                cliente_telefono=cliente_tel,
                impuestos_total=iva_calc,
                codigo_fiscal=cod_fiscal,
                fiscal_qr_url=qr_url,
                es_cortesia=es_cortesia,
                autorizado_por=autorizado_por,
                mesa_nombre=mesa_nombre,
                tipo_servicio=tipo_servicio,
                domiciliario=domiciliario,
                valor_domicilio=valor_domicilio,
                monto_recibido=monto_recibido,
                cambio=cambio,
                cotizacion_id=p.get("cotizacion_id"),
                usuario_id=self._usuario_id(),
            )
            if not exito:
                return {"ok": False, "error": msg_db}

            ticket_grupo = res.get("ticket_grupo", "")
            ticket_text = tickets.generar_texto_ticket(
                cfg,
                carrito,
                metodo_pago="Cortesía" if es_cortesia else metodo,
                subtotal=subtotal,
                descuento=0.0 if es_cortesia else descuento,
                propina=0.0 if es_cortesia else propina,
                valor_domicilio=valor_domicilio,
                iva_calculado=iva_calc,
                pagos_mixtos=pagos_mixtos,
                monto_recibido=monto_recibido,
                cambio=cambio,
                cliente_nombre=cliente_nombre,
                cliente_identificacion=cliente_id,
                mesa_nombre=mesa_nombre,
                domiciliario=domiciliario,
                direccion_domicilio=direccion_dom,
                cajero=self._user_dict()["nombre"],
                ticket_id=ticket_grupo,
                es_cortesia=bool(es_cortesia),
                autorizado_por=autorizado_por,
            )

            print_status = None
            if p.get("imprimir"):
                imp_nombre = cfg.get("impresora_ticket") or ""
                if imp_nombre:
                    p_ok, p_msg = printer.enviar_impresion_directa(imp_nombre, ticket_text)
                    print_status = {"ok": bool(p_ok), "mensaje": p_msg}
                else:
                    print_status = {"ok": False, "mensaje": "No hay impresora térmica configurada."}

            return {
                "ok": True,
                "mensaje": msg_db,
                "resultado": res,
                "total_cobrado": float(res.get("total_cobrado", total_base)),
                "cambio": float(res.get("cambio", cambio)),
                "ticket_grupo": ticket_grupo,
                "ticket_text": ticket_text,
                "print_status": print_status,
                "alertas_stock": int(database.obtener_alertas_stock() or 0),
            }
        finally:
            self._checkout_lock.release()

    def send_cart_to_mesa(self, mesa_id, items, cliente_nombre=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        mid = _safe_int(mesa_id)
        mesa = database.obtener_mesa_por_id(mid)
        if not mesa:
            return {"ok": False, "error": "Mesa no encontrada."}
        if not items:
            return {"ok": False, "error": "El pedido está vacío."}
        if mesa["estado"] == "Libre":
            database.abrir_mesa(
                mid,
                cliente_nombre=str(cliente_nombre or "").strip(),
                mesero=self._user_dict()["nombre"],
            )
        elif cliente_nombre and not mesa.get("cliente_nombre"):
            database.abrir_mesa(
                mid,
                cliente_nombre=str(cliente_nombre).strip(),
                mesero=mesa.get("mesero") or self._user_dict()["nombre"],
                cliente_telefono=mesa.get("cliente_telefono") or "",
                direccion=mesa.get("direccion") or "",
                domiciliario=mesa.get("domiciliario") or "",
                costo_domicilio=mesa.get("costo_domicilio") or 0.0,
                notas=mesa.get("notas") or "",
            )
        count = 0
        for it in items:
            qty = _safe_int(it.get("cantidad"), 0)
            if qty <= 0:
                continue
            database.agregar_item_mesa(
                mid,
                _safe_int(it.get("id")),
                str(it.get("codigo") or ""),
                str(it.get("nombre") or ""),
                _safe_float(it.get("precio"), 0.0),
                qty,
                str(it.get("nota") or "").strip(),
            )
            count += qty
        return {
            "ok": True,
            "mensaje": f"{count} unidad(es) enviadas a {mesa['nombre']}.",
            "mesa": database.obtener_mesa_por_id(mid),
        }

    def print_ticket(self, texto):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        cfg = self._cfg()
        imp = cfg.get("impresora_ticket") or ""
        if not imp:
            return {"ok": False, "error": "Configura una impresora térmica en Ajustes."}
        p_ok, p_msg = printer.enviar_impresion_directa(imp, str(texto or ""))
        return {"ok": bool(p_ok), "mensaje": p_msg, "error": "" if p_ok else p_msg}

    def save_ticket_pdf(self, texto, sugerido="ticket_ronda.pdf"):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        path = self._save_dialog("Guardar comprobante PDF", sugerido, ("Archivos PDF (*.pdf)",))
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            lineas = str(texto or "").splitlines()
            pdf.generar_pdf_ticket(lineas, path)
            return {"ok": True, "mensaje": f"PDF guardado en {path}", "path": path}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---- Mesas y Barra ----
    def get_mesas(self, tipo="Todas"):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        return {"ok": True, "mesas": database.obtener_mesas(tipo)}

    def get_mesa_detail(self, mesa_id):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        mid = _safe_int(mesa_id)
        mesa = database.obtener_mesa_por_id(mid)
        if not mesa:
            return {"ok": False, "error": "Mesa no encontrada."}
        items = database.obtener_items_mesa(mid)
        return {"ok": True, "mesa": mesa, "items": items}

    def create_mesa(self, nombre, tipo="Mesa"):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        nom = str(nombre or "").strip()
        if not nom:
            return {"ok": False, "error": "Ingresa un nombre para la mesa o barra."}
        res = database.crear_mesa(nom, str(tipo or "Mesa"))
        ok_m = res[0] if isinstance(res, tuple) else bool(res)
        msg_m = res[1] if isinstance(res, tuple) and len(res) > 1 else "Creada."
        return {"ok": bool(ok_m), "mensaje": msg_m, "mesas": database.obtener_mesas("Todas")}

    def create_domicilio(self, payload):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        cli = str(p.get("cliente_nombre") or "").strip()
        dir_txt = str(p.get("direccion") or "").strip()
        if not cli or not dir_txt:
            return {"ok": False, "error": "Nombre del cliente y dirección son obligatorios."}
        res = database.crear_domicilio(
            cli,
            str(p.get("cliente_telefono") or "").strip(),
            dir_txt,
            str(p.get("domiciliario") or "").strip(),
            max(0.0, _safe_float(p.get("costo_domicilio"), 0.0)),
            str(p.get("notas") or "").strip(),
        )
        ok_d = res[0] if isinstance(res, tuple) else bool(res)
        msg_d = res[1] if isinstance(res, tuple) and len(res) > 1 else "Domicilio creado."
        mesa_id = res[2] if isinstance(res, tuple) and len(res) > 2 else None
        return {"ok": bool(ok_d), "mensaje": msg_d, "mesa_id": mesa_id, "mesas": database.obtener_mesas("Todas")}

    def delete_mesa(self, mesa_id):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.eliminar_mesa(_safe_int(mesa_id))
        ok_m = res[0] if isinstance(res, tuple) else bool(res)
        msg_m = res[1] if isinstance(res, tuple) and len(res) > 1 else "Eliminada."
        return {"ok": bool(ok_m), "mensaje": msg_m, "mesas": database.obtener_mesas("Todas")}

    def edit_mesa_data(self, mesa_id, payload):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        mid = _safe_int(mesa_id)
        p = payload or {}
        database.abrir_mesa(
            mid,
            cliente_nombre=str(p.get("cliente_nombre") or "").strip(),
            mesero=str(p.get("mesero") or self._user_dict()["nombre"]).strip(),
            cliente_telefono=str(p.get("cliente_telefono") or "").strip(),
            direccion=str(p.get("direccion") or "").strip(),
            domiciliario=str(p.get("domiciliario") or "").strip(),
            costo_domicilio=max(0.0, _safe_float(p.get("costo_domicilio"), 0.0)),
            notas=str(p.get("notas") or "").strip(),
        )
        return {"ok": True, "mesa": database.obtener_mesa_por_id(mid), "mesas": database.obtener_mesas("Todas")}

    def add_mesa_item(self, mesa_id, pid, codigo, nombre, precio, cant=1, nota=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        mid = _safe_int(mesa_id)
        mesa = database.obtener_mesa_por_id(mid)
        if not mesa:
            return {"ok": False, "error": "Mesa no encontrada."}
        if mesa["estado"] == "Libre":
            database.abrir_mesa(mid, mesero=self._user_dict()["nombre"])
        database.agregar_item_mesa(mid, _safe_int(pid), str(codigo or ""), str(nombre or ""), _safe_float(precio), max(1, _safe_int(cant, 1)), str(nota or "").strip())
        return {"ok": True, "mesa": database.obtener_mesa_por_id(mid), "items": database.obtener_items_mesa(mid)}

    def update_mesa_item_qty(self, item_id, nueva_cant, mesa_id=None):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        database.actualizar_cantidad_item_mesa(_safe_int(item_id), _safe_int(nueva_cant))
        if mesa_id:
            mid = _safe_int(mesa_id)
            return {"ok": True, "mesa": database.obtener_mesa_por_id(mid), "items": database.obtener_items_mesa(mid)}
        return {"ok": True}

    def remove_mesa_item(self, item_id, mesa_id=None):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        database.eliminar_item_mesa(_safe_int(item_id))
        if mesa_id:
            mid = _safe_int(mesa_id)
            return {"ok": True, "mesa": database.obtener_mesa_por_id(mid), "items": database.obtener_items_mesa(mid)}
        return {"ok": True}

    def send_comanda(self, mesa_id):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        mid = _safe_int(mesa_id)
        mesa = database.obtener_mesa_por_id(mid)
        if not mesa:
            return {"ok": False, "error": "Mesa no encontrada."}
        items = database.obtener_items_mesa(mid)
        pendientes = [it for it in items if not it.get("impreso_comanda")]
        if not pendientes:
            return {"ok": False, "error": "No hay productos pendientes de comanda."}
        cfg = self._cfg()
        texto = tickets.generar_texto_comanda(cfg, mesa, pendientes, usuario=self._user_dict()["nombre"])
        database.marcar_comanda_impresa(mid)
        print_status = None
        if cfg.get("impresora_ticket"):
            p_ok, p_msg = printer.enviar_impresion_directa(cfg["impresora_ticket"], texto)
            print_status = {"ok": bool(p_ok), "mensaje": p_msg}
        return {
            "ok": True,
            "texto": texto,
            "print_status": print_status,
            "mesa": database.obtener_mesa_por_id(mid),
            "items": database.obtener_items_mesa(mid),
        }

    def get_precuenta(self, mesa_id):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        mid = _safe_int(mesa_id)
        mesa = database.obtener_mesa_por_id(mid)
        if not mesa:
            return {"ok": False, "error": "Mesa no encontrada."}
        items = database.obtener_items_mesa(mid)
        if not items:
            return {"ok": False, "error": "La mesa no tiene consumos registrados."}
        cfg = self._cfg()
        pct = float(cfg.get("propina_porcentaje") if cfg.get("propina_porcentaje") is not None else 10.0)
        texto = tickets.generar_texto_precuenta(cfg, mesa, items, propina_pct=pct)
        return {"ok": True, "texto": texto, "mesa": mesa}

    def move_or_merge_mesa(self, origen_id, destino_id):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.mover_o_unir_mesa(_safe_int(origen_id), _safe_int(destino_id))
        ok_m = res[0] if isinstance(res, tuple) else bool(res)
        msg_m = res[1] if isinstance(res, tuple) and len(res) > 1 else "Operación realizada."
        return {"ok": bool(ok_m), "mensaje": msg_m, "mesas": database.obtener_mesas("Todas")}

    def release_mesa(self, mesa_id):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        mid = _safe_int(mesa_id)
        items = database.obtener_items_mesa(mid)
        if items and not self._es_admin():
            return {"ok": False, "error": "Solo un Administrador puede liberar una mesa con consumos."}
        database.liberar_mesa(mid)
        return {"ok": True, "mensaje": "Mesa liberada.", "mesas": database.obtener_mesas("Todas")}

    def checkout_mesa(self, mesa_id, checkout_payload, item_qty_map=None):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        mid = _safe_int(mesa_id)
        mesa = database.obtener_mesa_por_id(mid)
        if not mesa:
            return {"ok": False, "error": "Mesa no encontrada."}
        items_all = database.obtener_items_mesa(mid)
        if not items_all:
            return {"ok": False, "error": "Esta mesa no tiene ítems para cobrar."}

        if item_qty_map:
            qty_map = {int(k): _safe_int(v) for k, v in item_qty_map.items()}
            selected = []
            for it in items_all:
                take = min(it["cantidad"], max(0, qty_map.get(it["item_id"], 0)))
                if take > 0:
                    selected.append({**it, "cantidad": take})
        else:
            selected = list(items_all)

        if not selected:
            return {"ok": False, "error": "Selecciona al menos un producto para cobrar."}

        payload = dict(checkout_payload or {})
        payload["items"] = selected
        payload["mesa_nombre"] = mesa["nombre"]
        payload["tipo_servicio"] = mesa["tipo"]
        payload.setdefault("cliente_nombre", mesa.get("cliente_nombre") or "")
        payload.setdefault("cliente_telefono", mesa.get("cliente_telefono") or "")
        payload.setdefault("domiciliario", mesa.get("domiciliario") or "")
        payload.setdefault("direccion_domicilio", mesa.get("direccion") or "")
        if not item_qty_map and mesa["tipo"] == "Domicilio":
            payload.setdefault("valor_domicilio", mesa.get("costo_domicilio") or 0.0)

        res = self.checkout(payload)
        if not res.get("ok"):
            return res

        # Descontar ítems cobrados o liberar mesa si fue cobro total
        if not item_qty_map:
            database.liberar_mesa(mid)
        else:
            for s in selected:
                orig = next((x for x in items_all if x["item_id"] == s["item_id"]), None)
                if orig:
                    rem = orig["cantidad"] - s["cantidad"]
                    if rem <= 0:
                        database.eliminar_item_mesa(s["item_id"])
                    else:
                        database.actualizar_cantidad_item_mesa(s["item_id"], rem)
            if not database.obtener_items_mesa(mid):
                database.liberar_mesa(mid)

        res["mesas"] = database.obtener_mesas("Todas")
        res["mesa_restante"] = database.obtener_mesa_por_id(mid)
        res["items_restantes"] = database.obtener_items_mesa(mid)
        return res

    # ---- Caja y Turnos ----
    def get_caja_state(self):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        turno = database.obtener_turno_abierto()
        es_admin = self._es_admin()
        resumen = None
        movimientos = []
        ventas_turno = []
        if turno:
            tid = turno[0]
            resumen = database.obtener_resumen_turno(tid)
            if not es_admin and resumen:
                # Cierre ciego para Cajero: ocultar montos esperados y utilidad
                resumen = {
                    "turno_id": resumen["turno_id"],
                    "apertura": resumen["apertura"],
                    "fecha_apertura": resumen["fecha_apertura"],
                    "cajero": resumen["cajero"],
                    "estado": resumen["estado"],
                    "transacciones": resumen["transacciones"],
                    "ciego": True,
                }
            with sqlite3.connect(database.DB_NAME) as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT id, fecha, tipo, COALESCE(metodo_pago, 'Efectivo'), monto, COALESCE(descripcion, '') FROM movimientos_caja WHERE turno_id = ? ORDER BY fecha DESC, id DESC",
                    (tid,),
                )
                movimientos = [
                    {"id": r[0], "fecha": r[1], "tipo": r[2], "metodo_pago": r[3], "monto": float(r[4] or 0), "descripcion": r[5]}
                    for r in cur.fetchall()
                ]
                if es_admin:
                    cur.execute(
                        "SELECT id, fecha, metodo_pago, total, COALESCE(cliente_nombre, ''), COALESCE(mesa_nombre, '') FROM ventas WHERE turno_id = ? ORDER BY fecha DESC, id DESC LIMIT 100",
                        (tid,),
                    )
                    ventas_turno = [
                        {"id": r[0], "fecha": r[1], "metodo_pago": r[2], "total": float(r[3] or 0), "cliente": r[4], "mesa": r[5]}
                        for r in cur.fetchall()
                    ]

        historial = []
        for h in database.obtener_historial_turnos(30):
            historial.append({
                "id": h[0],
                "cajero": h[1],
                "fecha_apertura": h[2],
                "fecha_cierre": h[3] or "",
                "monto_apertura": float(h[4] or 0),
                "esperado": float(h[5] or 0) if es_admin else None,
                "real": float(h[6] or 0),
                "diferencia": float(h[7] or 0) if es_admin else None,
                "estado": h[8],
            })

        return {
            "ok": True,
            "es_admin": es_admin,
            "turno": (
                {"id": turno[0], "monto_apertura": float(turno[1] or 0), "fecha_apertura": turno[2], "cajero": turno[3], "usuario_id": turno[4]}
                if turno
                else None
            ),
            "resumen": resumen,
            "movimientos": movimientos,
            "ventas_turno": ventas_turno,
            "historial": historial,
            "whatsapp_dueno": self._cfg().get("whatsapp_dueno") or "",
        }

    def open_turno(self, monto_apertura):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.abrir_turno_caja(self._usuario_id(), max(0.0, _safe_float(monto_apertura, 0.0)))
        ok_t = res[0] if isinstance(res, tuple) else bool(res)
        msg_t = res[1] if isinstance(res, tuple) and len(res) > 1 else "Turno abierto."
        return {"ok": bool(ok_t), "mensaje": msg_t, "state": self.get_caja_state()}

    def add_turno_movimiento(self, tipo, monto, descripcion, metodo_pago="Efectivo"):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        turno = database.obtener_turno_abierto()
        if not turno:
            return {"ok": False, "error": "No hay un turno de caja abierto."}
        ok_m, msg_m = database.registrar_movimiento_caja(
            turno[0],
            str(tipo),
            max(0.0, _safe_float(monto, 0.0)),
            str(descripcion or "").strip() or str(tipo),
            str(metodo_pago or "Efectivo"),
        )
        return {"ok": bool(ok_m), "mensaje": msg_m, "state": self.get_caja_state()}

    def close_turno(self, monto_cierre_real):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        turno = database.obtener_turno_abierto()
        if not turno:
            return {"ok": False, "error": "No hay un turno abierto."}
        tid = turno[0]
        real = max(0.0, _safe_float(monto_cierre_real, 0.0))
        ok_c, msg_c, esperado, diferencia = database.cerrar_turno_caja_mejorado(tid, real)
        resumen = database.obtener_resumen_turno(tid)
        texto = tickets.generar_texto_cierre_turno(self._cfg(), resumen, cierre_real=real, incluir_utilidad=self._es_admin())
        return {
            "ok": bool(ok_c),
            "mensaje": msg_c,
            "esperado": float(esperado),
            "real": real,
            "diferencia": float(diferencia),
            "texto_cierre": texto,
            "whatsapp_dueno": self._cfg().get("whatsapp_dueno") or "",
            "state": self.get_caja_state(),
        }

    def get_turno_report_text(self, turno_id):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        resumen = database.obtener_resumen_turno(_safe_int(turno_id))
        if not resumen:
            return {"ok": False, "error": "Turno no encontrado."}
        texto = tickets.generar_texto_cierre_turno(self._cfg(), resumen, incluir_utilidad=self._es_admin())
        return {"ok": True, "texto": texto}

    # ---- Créditos (Fiados) ----
    def get_creditos(self):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        rows = database.obtener_cuentas_cobrar()
        cuentas = []
        total_pendiente = 0.0
        for r in rows:
            # (id, cliente_nombre, monto_total, saldo_pendiente, estado, fecha_registro, cliente_telefono, notas)
            saldo = float(r[3] or 0)
            if r[4] == "Pendiente":
                total_pendiente += saldo
            cuentas.append({
                "id": r[0],
                "cliente_nombre": r[1] or "",
                "monto_total": float(r[2] or 0),
                "saldo_pendiente": saldo,
                "estado": r[4] or "Pendiente",
                "fecha_registro": r[5] or "",
                "cliente_telefono": r[6] or "",
                "notas": r[7] or "",
            })
        return {"ok": True, "cuentas": cuentas, "total_pendiente": total_pendiente}

    def register_abono(self, cuenta_id, monto, metodo_pago="Efectivo"):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.registrar_abono_cuenta(_safe_int(cuenta_id), max(0.0, _safe_float(monto, 0.0)), str(metodo_pago or "Efectivo"))
        ok_a = res[0] if isinstance(res, tuple) else bool(res)
        msg_a = res[1] if isinstance(res, tuple) and len(res) > 1 else "Abono registrado."
        return {"ok": bool(ok_a), "mensaje": msg_a, "data": self.get_creditos()}

    def get_abonos(self, cuenta_id):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        rows = database.obtener_abonos_cuenta(_safe_int(cuenta_id))
        return {
            "ok": True,
            "abonos": [{"id": r[0], "fecha": r[1], "monto": float(r[2] or 0), "metodo_pago": r[3]} for r in rows],
        }

    # ---- Inventario ----
    def bodegas(self, accion="listar", datos=None):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        try:
            if accion == "listar":
                return {"ok": True, **database.resumen_bodegas()}
            if accion == "catalogo":
                return {"ok": True, "bodegas": database.catalogo_bodegas()}
            database.operar_bodega(accion, datos or {}, self._usuario_id())
            return {"ok": True}
        except (ValueError, TypeError, OverflowError, sqlite3.Error) as exc:
            return {"ok": False, "error": str(exc)}

    def get_inventario(self, filtro=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        es_admin = self._es_admin()
        prods = [_format_product_tuple(p, include_cost=es_admin) for p in database.obtener_productos(str(filtro or ""))]
        cats = [{"id": c[0], "nombre": c[1], "descripcion": c[2] or "", "color": c[3] or "#FFAD00", "orden": c[4] or 0} for c in database.obtener_categorias()]
        provs = [{"id": pr[0], "nombre": pr[1]} for pr in database.obtener_proveedores("")]
        return {
            "ok": True,
            "es_admin": es_admin,
            "productos": prods,
            "categorias": cats,
            "proveedores": provs,
            "alertas_stock": int(database.obtener_alertas_stock() or 0),
        }

    def save_producto(self, payload):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        pid = _safe_int(p.get("id"), 0)
        codigo = str(p.get("codigo") or "").strip()
        nombre = str(p.get("nombre") or "").strip()
        categoria = str(p.get("categoria") or "General").strip()
        costo = max(0.0, _safe_float(p.get("precio_costo"), 0.0))
        venta = max(0.0, _safe_float(p.get("precio_venta"), 0.0))
        stock = max(0, _safe_int(p.get("stock"), 0))
        stock_min = max(0, _safe_int(p.get("stock_minimo"), 0))
        unidad = str(p.get("unidad_medida") or "Unidad").strip()
        img_ruta = str(p.get("imagen_ruta") or "").strip()
        prov_id = _safe_int(p.get("proveedor_id"), 0) or None

        if not nombre:
            return {"ok": False, "error": "El nombre del producto es obligatorio."}
        if venta <= 0:
            return {"ok": False, "error": "El precio de venta debe ser mayor a $0."}

        if pid > 0:
            res = database.actualizar_producto_completo(pid, codigo, nombre, categoria, costo, venta, stock, stock_min, img_ruta, unidad, prov_id, self._usuario_id())
        else:
            res = database.insertar_producto(codigo, nombre, categoria, costo, venta, stock, stock_min, img_ruta, unidad, prov_id, self._usuario_id())
        ok_p = res[0] if isinstance(res, tuple) else bool(res)
        msg_p = res[1] if isinstance(res, tuple) and len(res) > 1 else ("Producto actualizado." if pid else "Producto creado.")
        return {"ok": bool(ok_p), "mensaje": msg_p}

    def delete_producto(self, pid):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.eliminar_producto(_safe_int(pid))
        ok_p = res[0] if isinstance(res, tuple) else bool(res)
        msg_p = res[1] if isinstance(res, tuple) and len(res) > 1 else "Producto eliminado."
        return {"ok": bool(ok_p), "mensaje": msg_p}

    def adjust_stock(self, pid, delta, motivo="Ajuste manual"):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.modificar_stock(_safe_int(pid), _safe_int(delta), self._usuario_id(), str(motivo or "Ajuste manual"))
        ok_s = res[0] if isinstance(res, tuple) else bool(res)
        msg_s = res[1] if isinstance(res, tuple) and len(res) > 1 else "Stock actualizado."
        return {"ok": bool(ok_s), "mensaje": msg_s}

    def pick_product_image(self):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        path = self._open_dialog("Seleccionar foto de producto", ("Imágenes (*.png;*.jpg;*.jpeg;*.webp)",))
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            dest_dir = _obtener_dir_imagenes()
            ext = os.path.splitext(path)[1].lower() or ".png"
            dest_name = f"prod_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')}{ext}"
            dest_path = os.path.join(dest_dir, dest_name)
            shutil.copy2(path, dest_path)
            return {"ok": True, "path": dest_path, "filename": os.path.basename(dest_path)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def add_categoria(self, nombre):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        nom = str(nombre or "").strip()
        if not nom:
            return {"ok": False, "error": "Ingresa un nombre de categoría."}
        res = database.insertar_categoria(nom, "", "#FFAD00", 0)
        ok_c = res[0] if isinstance(res, tuple) else bool(res)
        msg_c = res[1] if isinstance(res, tuple) and len(res) > 1 else "Categoría añadida."
        return {"ok": bool(ok_c), "mensaje": msg_c}

    def delete_categoria(self, cid):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        database.eliminar_categoria(_safe_int(cid))
        return {"ok": True, "mensaje": "Categoría eliminada."}

    def load_bar_template(self):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.cargar_plantilla_estanco_bar()
        ok_t = res[0] if isinstance(res, tuple) else bool(res)
        msg_t = res[1] if isinstance(res, tuple) and len(res) > 1 else f"Plantilla cargada ({res} productos)."
        return {"ok": bool(ok_t), "mensaje": msg_t}

    def import_csv_dialog(self):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        path = self._open_dialog(
            "Importar inventario (Excel o CSV)",
            ("Excel o CSV (*.xlsx;*.csv)", "Archivos Excel (*.xlsx)", "Archivos CSV (*.csv)"),
        )
        if not path:
            return {"ok": False, "cancelled": True}
        res = database.importar_productos_archivo(path, self._usuario_id())
        ok_i = res[0] if isinstance(res, tuple) else bool(res)
        msg_i = res[1] if isinstance(res, tuple) and len(res) > 1 else "Archivo importado."
        return {"ok": bool(ok_i), "mensaje": msg_i}

    def import_inventory_dialog(self):
        return self.import_csv_dialog()

    def export_inventario_csv(self, filtro=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        import csv
        include_cost = self._es_admin()
        rows = database.obtener_productos(str(filtro or ""))
        empresa = re.sub(r"[^a-zA-Z0-9_-]+", "_", (self._cfg().get("nombre_empresa") or "ronda").strip()).strip("_") or "ronda"
        default_name = f"inventario_{empresa}_{datetime.date.today()}.csv"
        path = self._save_dialog("Exportar inventario CSV", default_name, ("CSV (*.csv)",))
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                headers = ["codigo", "nombre", "categoria", "unidad_medida"]
                if include_cost:
                    headers.append("precio_costo")
                headers.extend(["precio_venta", "stock", "stock_minimo"])
                w.writerow(headers)
                for p in rows:
                    # (id, codigo, nombre, categoria, costo, venta, stock, stock_min, margen, unidad, es_combo, img)
                    line = [p[1] or "", p[2] or "", p[3] or "General", p[9] or "Unidad"]
                    if include_cost:
                        line.append(round(float(p[4] or 0), 2))
                    line.extend([round(float(p[5] or 0), 2), int(p[6] or 0), int(p[7] or 0)])
                    w.writerow(line)
            return {"ok": True, "mensaje": f"Inventario CSV exportado ({len(rows)} prod.) en {path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _escribir_inventario_excel(self, path, empresa_raw, rows, include_cost=True):
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment

        rows_sorted = sorted(
            rows or [],
            key=lambda p: ((p[3] or "General").lower(), (p[2] or "").lower()),
        )
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Inventario"
        ws.append([f"Inventario — {empresa_raw} ({datetime.datetime.now().strftime('%Y-%m-%d %H:%M')})"])
        ws.append([])
        headers = ["Código", "Producto", "Categoría", "Unidad"]
        if include_cost:
            headers.append("Precio Costo")
        headers.extend(["Precio Venta", "Stock", "Stock Mínimo"])
        if include_cost:
            headers.append("Valor Costo")
        headers.append("Valor Venta")
        ws.append(headers)
        head_row = 3
        head_fill = PatternFill("solid", fgColor="1E293B")
        head_font = Font(color="FFFFFF", bold=True)
        for ci in range(1, len(headers) + 1):
            cell = ws.cell(row=head_row, column=ci)
            cell.fill = head_fill
            cell.font = head_font
            cell.alignment = Alignment(horizontal="center" if ci >= 5 else "left")

        total_unidades = 0
        total_costo = 0.0
        total_venta = 0.0
        for p in rows_sorted:
            codigo = p[1] or ""
            nombre = p[2] or ""
            cat = p[3] or "General"
            costo = float(p[4] or 0)
            venta = float(p[5] or 0)
            stock = int(p[6] or 0)
            stock_min = int(p[7] or 0)
            unidad = p[9] or "Unidad"
            es_combo = int(p[10] or 0)
            v_costo = 0.0 if es_combo else costo * stock
            v_venta = 0.0 if es_combo else venta * stock
            if not es_combo:
                total_unidades += stock
                total_costo += v_costo
                total_venta += v_venta
            line = [codigo, nombre, cat, unidad]
            if include_cost:
                line.append(costo)
            line.extend([venta, stock, stock_min])
            if include_cost:
                line.append(v_costo)
            line.append(v_venta)
            ws.append(line)

        ws.append([])
        tot_line = ["", f"TOTAL ({len(rows_sorted)} productos)", "", ""]
        if include_cost:
            tot_line.append("")
        tot_line.extend(["", total_unidades, ""])
        if include_cost:
            tot_line.append(total_costo)
        tot_line.append(total_venta)
        ws.append(tot_line)
        last_row = ws.max_row
        for ci in range(1, len(headers) + 1):
            ws.cell(row=last_row, column=ci).font = Font(bold=True)

        # Formato numérico moneda COP y ancho automático
        money_cols = [5, 6, 9, 10] if include_cost else [5, 8]
        for r_idx in range(head_row + 1, last_row + 1):
            for mc in money_cols:
                cell = ws.cell(row=r_idx, column=mc)
                if isinstance(cell.value, (int, float)):
                    cell.number_format = '#,##0'
        for col in ws.columns:
            col_letter = col[0].column_letter
            max_len = 0
            for cell in col:
                val = "" if cell.value is None else str(cell.value)
                if cell.row == 1:
                    continue
                if len(val) > max_len:
                    max_len = len(val)
            ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 42)
        ws.freeze_panes = "A4"
        wb.save(path)
        if sys.platform.startswith("win"):
            try:
                os.startfile(path)
            except Exception:
                pass
        return len(rows_sorted)

    def export_inventario_excel(self, filtro=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            return {"ok": False, "error": "openpyxl no está disponible. Usa el botón 'CSV'."}
        include_cost = self._es_admin()
        rows = database.obtener_productos(str(filtro or ""))
        empresa_raw = (self._cfg().get("nombre_empresa") or "Ronda").strip()
        empresa = re.sub(r"[^a-zA-Z0-9_-]+", "_", empresa_raw).strip("_") or "ronda"
        default_name = f"inventario_{empresa}_{datetime.date.today()}.xlsx"
        path = self._save_dialog("Descargar inventario en Excel", default_name, ("Excel (*.xlsx)",))
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            count = self._escribir_inventario_excel(path, empresa_raw, rows, include_cost=include_cost)
            return {"ok": True, "mensaje": f"Excel guardado ({count} productos) en {path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def creator_export_negocio_excel(self, negocio_id):
        ok, msg = self._require_creator()
        if not ok:
            return {"ok": False, "error": msg}
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            return {"ok": False, "error": "openpyxl no está disponible en esta versión del ejecutable."}
        nid = str(negocio_id or "").strip()
        entry, db_path = database.obtener_ruta_negocio_por_id(nid)
        if not entry or not os.path.isfile(db_path):
            return {"ok": False, "error": "No se encontró la base de datos local de ese negocio."}
        empresa_raw = (entry.get("nombre") or nid).strip()
        empresa = re.sub(r"[^a-zA-Z0-9_-]+", "_", empresa_raw).strip("_") or "ronda"
        default_name = f"inventario_{empresa}_{datetime.date.today()}.xlsx"
        path = self._save_dialog("Descargar inventario en Excel", default_name, ("Excel (*.xlsx)",))
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            rows = database.obtener_productos_de_db(db_path)
            count = self._escribir_inventario_excel(path, empresa_raw, rows, include_cost=True)
            return {"ok": True, "mensaje": f"Excel de '{empresa_raw}' guardado ({count} productos) en {path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def create_combo(self, payload):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        nombre = str(p.get("nombre") or "").strip()
        precio = max(0.0, _safe_float(p.get("precio_venta"), 0.0))
        componentes = []
        for c in p.get("componentes") or []:
            if not isinstance(c, dict) or type(c.get("id")) is not int or type(c.get("cantidad")) is not int:
                return {"ok": False, "error": "Revisa el producto y la cantidad entera de cada componente."}
            componentes.append({"producto_id": c["id"], "cantidad": c["cantidad"]})
        if not nombre or precio <= 0 or not componentes:
            return {"ok": False, "error": "Nombre, precio y al menos un componente son obligatorios."}
        res = database.crear_combo(nombre, precio, componentes, str(p.get("categoria") or "Combos"), str(p.get("codigo") or "").strip() or None)
        ok_c = res[0] if isinstance(res, tuple) else bool(res)
        msg_c = res[1] if isinstance(res, tuple) and len(res) > 1 else "Combo creado."
        return {"ok": bool(ok_c), "mensaje": msg_c}

    def get_kardex(self, pid):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        rows = database.obtener_kardex_producto(_safe_int(pid))
        return {
            "ok": True,
            "movimientos": [
                {"fecha": r[0], "tipo": r[1], "cantidad": int(r[2] or 0), "stock_anterior": int(r[3] or 0), "stock_nuevo": int(r[4] or 0), "motivo": r[5] or "", "usuario": r[6] or "Sistema"}
                for r in rows
            ],
        }

    def register_merma(self, pid, cant, motivo):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.registrar_merma(_safe_int(pid), max(1, _safe_int(cant, 1)), str(motivo or "Merma").strip(), self._usuario_id())
        ok_m = res[0] if isinstance(res, tuple) else bool(res)
        msg_m = res[1] if isinstance(res, tuple) and len(res) > 1 else "Merma registrada."
        return {"ok": bool(ok_m), "mensaje": msg_m}

    def get_mermas(self):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        rows = database.obtener_mermas()
        return {
            "ok": True,
            "mermas": [
                {"id": r[0], "producto": r[1], "cantidad": int(r[2] or 0), "motivo": r[3] or "", "fecha": r[4], "usuario": r[5] or "Sistema"}
                for r in rows
            ],
        }

    # ---- Historial y Analíticas ----
    def get_reportes(self, filtro_fecha="Hoy", fecha_especifica=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        f_esp = str(fecha_especifica or "").strip() or None
        resumen = database.obtener_resumen_ventas(filtro_fecha, f_esp) or {}
        if not self._es_admin():
            resumen = dict(resumen)
            resumen["utilidad"] = None
        rows = database.obtener_ventas_reporte(filtro_fecha, f_esp)
        ventas = []
        for r in rows:
            # (id, codigo, nombre, cantidad, precio_unitario, total, fecha, metodo_pago, descuento, cliente_nombre, cliente_identificacion, impuestos, codigo_fiscal, fiscal_qr_url, es_cortesia, autorizado_por, propina, mesa_nombre, ticket_grupo)
            ventas.append({
                "id": r[0],
                "codigo": r[1] or "",
                "nombre": r[2] or "",
                "cantidad": int(r[3] or 0),
                "precio_unitario": float(r[4] or 0),
                "total": float(r[5] or 0),
                "fecha": r[6] or "",
                "metodo_pago": r[7] or "",
                "descuento": float(r[8] or 0),
                "cliente_nombre": r[9] or "",
                "cliente_identificacion": r[10] or "",
                "impuestos": float(r[11] or 0),
                "es_cortesia": int(r[14] or 0),
                "autorizado_por": r[15] or "",
                "propina": float(r[16] or 0),
                "mesa_nombre": r[17] or "",
                "ticket_grupo": r[18] or "",
            })
        return {"ok": True, "es_admin": self._es_admin(), "resumen": resumen, "ventas": ventas}

    def get_desglose_productos(self, filtro="Hoy", fecha=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        if filtro not in ("Hoy", "Ayer", "Esta semana", "Este mes", "Todo", "Fecha específica"):
            return {"ok": False, "error": "Periodo inválido."}
        if filtro == "Fecha específica":
            try:
                periodo = datetime.date.fromisoformat(fecha).isoformat()
            except (TypeError, ValueError):
                return {"ok": False, "error": "Selecciona una fecha válida."}
        else:
            fecha = None
            periodo = filtro
            if filtro in ("Hoy", "Ayer"):
                periodo = str(datetime.date.today() - datetime.timedelta(days=int(filtro == "Ayer")))
        cfg = self._cfg()
        rows = database.desglose_productos_periodo(filtro, fecha)
        lines = [tickets._centrar(cfg.get("nombre_empresa") or "Ronda"), tickets._centrar(periodo)]
        lines.extend(tickets.desglose_productos(rows))
        return {"ok": True, "texto": "\n".join(lines), "whatsapp_dueno": cfg.get("whatsapp_dueno") or ""}

    def get_finanzas(self, desde=None, hasta=None):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        try:
            return {"ok": True, **database.resumen_financiero(desde, hasta)}
        except (ValueError, sqlite3.Error) as exc:
            return {"ok": False, "error": str(exc)}

    def registrar_finanza(self, datos):
        ok, msg = self._require_admin()
        if not ok or not isinstance(datos, dict):
            return {"ok": False, "error": msg or "Datos inválidos."}
        try:
            database.registrar_finanza(datos, self._usuario_id())
            return {"ok": True}
        except (ValueError, sqlite3.Error, OverflowError) as exc:
            return {"ok": False, "error": str(exc)}

    def get_analytics(self, filtro_fecha="Este mes", fecha_especifica=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        f_esp = str(fecha_especifica or "").strip() or None
        resumen = database.obtener_resumen_ventas(filtro_fecha, f_esp) or {}
        top_raw = database.obtener_top_productos(filtro_fecha, f_esp, 5) or []
        top = [{"nombre": r[0], "unidades": int(r[1] or 0)} for r in top_raw]

        # Serie temporal agrupada por día (ISO YYYY-MM-DD) usando las ventas filtradas
        rows = database.obtener_ventas_reporte(filtro_fecha, f_esp)
        por_dia = {}
        for r in rows:
            fecha_str = str(r[6] or "")
            dia = fecha_str[:10] if len(fecha_str) >= 10 else fecha_str
            if dia:
                linea_total = 0.0 if int(r[14] or 0) == 1 else float(r[5] or 0)
                por_dia[dia] = por_dia.get(dia, 0.0) + linea_total
        serie = [{"fecha": d, "label": d[5:], "total": por_dia[d]} for d in sorted(por_dia.keys())]

        metodos = [
            {"metodo": "Efectivo", "total": float(resumen.get("efe", 0) or 0)},
            {"metodo": "Nequi", "total": float(resumen.get("nequi", 0) or 0)},
            {"metodo": "Daviplata", "total": float(resumen.get("daviplata", 0) or 0)},
            {"metodo": "Transferencia", "total": float(resumen.get("transferencia", 0) or 0)},
            {"metodo": "Datáfono", "total": float(resumen.get("datafono", 0) or 0)},
            {"metodo": "Fiado", "total": float(resumen.get("fiado", 0) or 0)},
        ]
        if float(resumen.get("otros", 0) or 0) > 0:
            metodos.append({"metodo": "Otros", "total": float(resumen.get("otros", 0) or 0)})

        if not self._es_admin():
            resumen = dict(resumen)
            resumen["utilidad"] = None

        return {
            "ok": True,
            "es_admin": self._es_admin(),
            "filtro": filtro_fecha,
            "has_data": len(rows) > 0,
            "resumen": resumen,
            "serie": serie,
            "metodos": metodos,
            "top": top,
        }

    def get_corte_hoy_text(self):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.obtener_resumen_ventas("Hoy", None) or {}
        cfg = self._cfg()
        emp = (cfg.get("nombre_empresa") or "MI NEGOCIO").upper()
        lines = [
            "=" * 32,
            emp.center(32),
            "CORTE DEL DIA".center(32),
            datetime.datetime.now().strftime("%d/%m/%Y %H:%M").center(32),
            "-" * 32,
            tickets._linea_par("Total Ventas:", f"${res.get('total', 0):,.0f}"),
            tickets._linea_par("Transacciones:", str(res.get("cant", 0))),
            tickets._linea_par("Efectivo:", f"${res.get('efe', 0):,.0f}"),
            tickets._linea_par("Nequi:", f"${res.get('nequi', 0):,.0f}"),
            tickets._linea_par("Daviplata:", f"${res.get('daviplata', 0):,.0f}"),
            tickets._linea_par("Transferencia:", f"${res.get('transferencia', 0):,.0f}"),
            tickets._linea_par("Datafono:", f"${res.get('datafono', 0):,.0f}"),
            tickets._linea_par("Fiado:", f"${res.get('fiado', 0):,.0f}"),
            tickets._linea_par("Propinas:", f"${res.get('propinas', 0):,.0f}"),
            tickets._linea_par("Descuentos:", f"${res.get('descuentos', 0):,.0f}"),
        ]
        if self._es_admin():
            lines.append(tickets._linea_par("Utilidad est.:", f"${res.get('utilidad', 0):,.0f}"))
        lines.extend(tickets.desglose_productos(database.desglose_productos_periodo("Hoy")))
        lines.append("=" * 32)
        return {"ok": True, "texto": "\n".join(lines) + "\n", "whatsapp_dueno": cfg.get("whatsapp_dueno") or ""}

    def reprint_sale_ticket(self, venta_id, ticket_grupo=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        cfg = self._cfg()
        tg = str(ticket_grupo or "").strip()
        rows = database.obtener_ventas_por_ticket(tg) if tg else []
        if rows:
            items = [{"nombre": r[2], "cantidad": r[3], "precio": r[4], "nota": ""} for r in rows]
            vids = [r[0] for r in rows]
            pm = database.obtener_pagos_mixtos_venta(vids)
            r0 = rows[0]
            texto = tickets.generar_texto_ticket(
                cfg,
                items,
                metodo_pago=r0[7],
                descuento=sum(float(x[8] or 0) for x in rows),
                propina=sum(float(x[16] or 0) for x in rows),
                valor_domicilio=float(r0[20] or 0),
                iva_calculado=sum(float(x[11] or 0) for x in rows),
                pagos_mixtos=pm,
                monto_recibido=float(r0[18] or 0),
                cambio=float(r0[19] or 0),
                cliente_nombre=r0[9] or "",
                cliente_identificacion=r0[10] or "",
                mesa_nombre=r0[17] or "",
                ticket_id=tg,
                es_copia=True,
                es_cortesia=bool(r0[14]),
                autorizado_por=r0[15] or "",
                fecha_str=str(r0[6] or "")[:16],
            )
            return {"ok": True, "texto": texto}
        # Fallback por venta_id individual
        rep = database.obtener_ventas_reporte("Todo", None)
        found = next((x for x in rep if x[0] == _safe_int(venta_id)), None)
        if not found:
            return {"ok": False, "error": "Venta no encontrada."}
        items = [{"nombre": found[2], "cantidad": found[3], "precio": found[4], "nota": ""}]
        texto = tickets.generar_texto_ticket(
            cfg,
            items,
            metodo_pago=found[7],
            descuento=float(found[8] or 0),
            propina=float(found[16] or 0),
            iva_calculado=float(found[11] or 0),
            cliente_nombre=found[9] or "",
            cliente_identificacion=found[10] or "",
            mesa_nombre=found[17] or "",
            ticket_id=str(found[0]),
            es_copia=True,
            es_cortesia=bool(found[14]),
            autorizado_por=found[15] or "",
            fecha_str=str(found[6] or "")[:16],
        )
        return {"ok": True, "texto": texto}

    def void_sale(self, venta_id):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.anular_venta(_safe_int(venta_id), self._usuario_id())
        ok_v = res[0] if isinstance(res, tuple) else bool(res)
        msg_v = res[1] if isinstance(res, tuple) and len(res) > 1 else "Venta anulada."
        return {"ok": bool(ok_v), "mensaje": msg_v}

    def partial_return(self, venta_id, cantidad):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.devolucion_parcial(_safe_int(venta_id), max(1, _safe_int(cantidad, 1)), self._usuario_id())
        ok_r = res[0] if isinstance(res, tuple) else bool(res)
        msg_r = res[1] if isinstance(res, tuple) and len(res) > 1 else "Devolución procesada."
        return {"ok": bool(ok_r), "mensaje": msg_r}

    def export_report_csv(self, filtro_fecha="Hoy", fecha_especifica=""):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        import csv
        f_esp = str(fecha_especifica or "").strip() or None
        rows = database.obtener_ventas_reporte(filtro_fecha, f_esp)
        path = self._save_dialog("Exportar reporte CSV", f"ventas_ronda_{datetime.date.today()}.csv", ("CSV (*.csv)",))
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["ID", "Ticket", "Código", "Producto", "Cant", "Precio Unit", "Descuento", "Propina", "Total", "Fecha", "Método", "Mesa", "Cliente", "CC/NIT"])
                for r in rows:
                    w.writerow([r[0], r[18], r[1], r[2], r[3], r[4], r[8], r[16], r[5], r[6], r[7], r[17], r[9], r[10]])
            return {"ok": True, "mensaje": f"CSV exportado en {path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def export_report_pdf(self, filtro_fecha="Hoy", fecha_especifica=""):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        f_esp = str(fecha_especifica or "").strip() or None
        resumen = database.obtener_resumen_ventas(filtro_fecha, f_esp) or {}
        rows = database.obtener_ventas_reporte(filtro_fecha, f_esp)
        path = self._save_dialog("Exportar reporte PDF", f"reporte_ronda_{datetime.date.today()}.pdf", ("PDF (*.pdf)",))
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            from utils import pdf_export
            pdf_export.generar_reporte_pdf(path, filtro_fecha, resumen, rows, self._cfg().get("nombre_empresa") or "Ronda")
            return {"ok": True, "mensaje": f"PDF exportado en {path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def backup_db(self):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        return self._do_backup_db()

    def _do_backup_db(self):
        nid = database.obtener_negocio_activo_id()
        default_name = f"ronda_{nid}_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.db"
        path = self._save_dialog("Guardar respaldo de base de datos", default_name, ("Base SQLite (*.db)",))
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            src = database.DB_NAME
            with sqlite3.connect(src) as sconn, sqlite3.connect(path) as dconn:
                sconn.backup(dconn)
            return {"ok": True, "mensaje": f"Respaldo guardado en {path}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---- Proveedores y Compras ----
    def get_proveedores(self, filtro=""):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        rows = database.obtener_proveedores(str(filtro or ""))
        provs = [
            {"id": r[0], "nombre": r[1], "contacto": r[2] or "", "telefono": r[3] or "", "email": r[4] or "", "direccion": r[5] or "", "notas": r[6] or ""}
            for r in rows
        ]
        prods = [_format_product_tuple(p, include_cost=self._es_admin()) for p in database.obtener_productos("")]
        compras = [
            {"id": c[0], "proveedor": c[1], "fecha": c[2], "total": float(c[3] or 0), "notas": c[4] or "", "usuario": c[5] or "Admin"}
            for c in database.obtener_historial_compras()
        ]
        if self._es_admin():
            condiciones = database.condiciones_compras()
            for compra in compras:
                compra.update(condiciones.get(compra["id"], {}))
        return {"ok": True, "es_admin": self._es_admin(), "proveedores": provs, "productos": prods, "compras": compras}

    def save_proveedor(self, payload):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        pid = _safe_int(p.get("id"), 0)
        nom = str(p.get("nombre") or "").strip()
        if not nom:
            return {"ok": False, "error": "El nombre del proveedor es obligatorio."}
        args = (nom, str(p.get("contacto") or "").strip(), str(p.get("telefono") or "").strip(), str(p.get("email") or "").strip(), str(p.get("direccion") or "").strip(), str(p.get("notas") or "").strip())
        if pid > 0:
            res = database.actualizar_proveedor(pid, *args)
        else:
            res = database.insertar_proveedor(*args)
        ok_p = res[0] if isinstance(res, tuple) else bool(res)
        msg_p = res[1] if isinstance(res, tuple) and len(res) > 1 else ("Proveedor actualizado." if pid else "Proveedor creado.")
        return {"ok": bool(ok_p), "mensaje": msg_p}

    def delete_proveedor(self, pid):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res = database.eliminar_proveedor(_safe_int(pid))
        ok_p = res[0] if isinstance(res, tuple) else bool(res)
        msg_p = res[1] if isinstance(res, tuple) and len(res) > 1 else "Proveedor eliminado."
        return {"ok": bool(ok_p), "mensaje": msg_p}

    def register_compra(self, payload):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        ok, mensaje = database.registrar_compra(
            p.get("proveedor_id"), self._usuario_id(), None, str(p.get("notas") or "").strip(),
            p.get("items"), forma=p.get("forma", "Contado"), anticipo=p.get("anticipo", 0),
            vencimiento=p.get("vencimiento"), orden_id=p.get("orden_id"),
            bodega_id=p.get("bodega_id", 1), lotes=p.get("lotes"))
        return {"ok": ok, "mensaje": mensaje, "error": "" if ok else mensaje}

    def documentos(self, accion, datos=None):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        p = datos or {}
        try:
            if accion == "listar":
                return {"ok": True, "docs": database.documentos_comerciales(),
                        "hoy": datetime.date.today().isoformat()}
            if accion == "crear":
                return {"ok": True, "id": database.crear_documento(p, self._usuario_id())}
            if accion == "cancelar":
                database.cancelar_documento(p.get("id"))
                return {"ok": True}
            if accion == "pdf":
                from utils.pdf_export import documento_comercial_pdf
                docs = database.documentos_comerciales(_safe_int(p.get("id")))
                if not docs:
                    raise ValueError("Documento inexistente.")
                doc = docs[0]
                ruta = self._save_dialog("Guardar documento", f"{doc['tipo']}-{doc['id']}.pdf", ["PDF (*.pdf)"])
                if not ruta:
                    return {"ok": False, "error": "Guardado cancelado."}
                documento_comercial_pdf(ruta if ruta.lower().endswith(".pdf") else ruta + ".pdf",
                                        doc, self._cfg().get("nombre_empresa") or "Ronda")
                return {"ok": True}
            raise ValueError("Acción desconocida.")
        except (ValueError, TypeError, KeyError, OverflowError, sqlite3.Error, OSError) as exc:
            return {"ok": False, "error": str(exc)}

    def get_compra_detail(self, compra_id):
        ok, msg = self._require_login()
        if not ok:
            return {"ok": False, "error": msg}
        rows = database.obtener_detalle_compra(_safe_int(compra_id))
        return {
            "ok": True,
            "items": [{"producto": r[0], "cantidad": int(r[1] or 0), "precio_unitario": float(r[2] or 0), "total": float(r[3] or 0)} for r in rows],
        }

    # ---- Ajustes y Usuarios ----
    def get_config_panel(self):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        cfg = self._cfg()
        sb_url, sb_key = sync.obtener_credenciales_supabase(cfg)
        return {
            "ok": True,
            "config": self._public_config(),
            "supabase_url": sb_url,
            "supabase_key": sb_key,
            "printers": printer.obtener_impresoras_sistema(),
            "users": [
                {"id": u[0], "usuario": u[1], "rol": u[2], "nombre": u[3] or u[1]}
                for u in database.obtener_usuarios()
            ],
            "licencia": self._lic_dict(),
            "sync": self.get_sync_status(),
            "version": updater.APP_VERSION,
        }

    def save_config(self, payload):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        p = payload or {}
        cfg = self._cfg()
        tema_norm = self._normalize_theme(p.get("tema") or cfg.get("tema") or "Light")
        db_tema = "Dark" if tema_norm == "dark" else "Light"
        database.guardar_configuracion(
            str(p.get("nombre_empresa") or cfg.get("nombre_empresa") or "Mi Estanco").strip(),
            str(p.get("propietario") if "propietario" in p else (cfg.get("propietario") or "")).strip(),
            str(p.get("telefono") if "telefono" in p else (cfg.get("telefono") or "")).strip(),
            str(p.get("direccion") if "direccion" in p else (cfg.get("direccion") or "")).strip(),
            str(p.get("mensaje_ticket") if "mensaje_ticket" in p else (cfg.get("mensaje_ticket") or "¡Gracias por su compra!")).strip(),
            str(p.get("impresora_ticket") if "impresora_ticket" in p else (cfg.get("impresora_ticket") or "")).strip(),
            str(p.get("pais_operacion") if "pais_operacion" in p else (cfg.get("pais_operacion") or "Colombia")).strip(),
            str(p.get("supabase_url") if "supabase_url" in p else (cfg.get("supabase_url") or "")).strip(),
            str(p.get("supabase_key") if "supabase_key" in p else (cfg.get("supabase_key") or "")).strip(),
            db_tema,
            str(p.get("whatsapp_dueno") if "whatsapp_dueno" in p else (cfg.get("whatsapp_dueno") or "")).strip(),
            max(0.0, min(30.0, _safe_float(p.get("propina_porcentaje", cfg.get("propina_porcentaje", 10.0)), 10.0))),
            str(p.get("tipo_negocio") if "tipo_negocio" in p else (cfg.get("tipo_negocio") or "Estanco / Resto-bar")).strip(),
        )
        return {"ok": True, "mensaje": "Configuración guardada.", "config": self._public_config()}

    def supabase_test(self, url, key):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        ok_t, msg_t = sync.probar_conexion_supabase(str(url or "").strip(), str(key or "").strip())
        return {"ok": bool(ok_t), "mensaje": msg_t, "error": "" if ok_t else msg_t}

    def supabase_sign_in(self, email, password):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        cfg = self._cfg()
        ok_s, msg_s = sync.iniciar_sesion_supabase(
            cfg.get("supabase_url") or "",
            cfg.get("supabase_key") or "",
            email,
            password,
        )
        return {
            "ok": bool(ok_s),
            "mensaje": msg_s,
            "error": "" if ok_s else msg_s,
            "config_panel": self.get_config_panel() if ok_s else None,
        }

    def supabase_sign_out(self):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        sync.cerrar_sesion_supabase()
        sync.estado_sincronizacion = "Sesión nube requerida"
        sync.ultimo_error = ""
        return {
            "ok": True,
            "mensaje": "Sesión en Supabase cerrada.",
            "config_panel": self.get_config_panel(),
        }

    def sync_push_now(self):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        ok_s, msg_s = sync.sincronizar_todo_ahora(self._cfg())
        return {
            "ok": bool(ok_s),
            "mensaje": msg_s if ok_s else "",
            "error": "" if ok_s else msg_s,
            "config_panel": self.get_config_panel(),
        }

    def sync_pull_now(self):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        sb_url, sb_key = sync.obtener_credenciales_supabase(self._cfg())
        ok_p, resumen, err = sync.descargar_datos_nube(sb_url, sb_key)
        if not ok_p:
            return {"ok": False, "error": err, "config_panel": self.get_config_panel()}
        txt = (
            f"Descargado: {resumen['productos']} prod., {resumen['ventas']} ventas, "
            f"{resumen['clientes']} clientes, {resumen['turnos_caja']} turnos."
        )
        return {"ok": True, "mensaje": txt, "resumen": resumen, "config_panel": self.get_config_panel()}

    def test_printer(self, nombre):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        cfg = self._cfg()
        texto = "\n".join([
            "=" * 32,
            (cfg.get("nombre_empresa") or "RONDA").upper().center(32),
            "PRUEBA DE IMPRESORA OK".center(32),
            datetime.datetime.now().strftime("%d/%m/%Y %H:%M").center(32),
            "=" * 32,
            "",
        ])
        p_ok, p_msg = printer.enviar_impresion_directa(str(nombre or ""), texto)
        return {"ok": bool(p_ok), "mensaje": p_msg, "error": "" if p_ok else p_msg}

    def create_user(self, usuario, clave, rol, nombre):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        u = str(usuario or "").strip()
        p = str(clave or "")
        if not u or len(p) < 4:
            return {"ok": False, "error": "Usuario obligatorio y clave mínimo 4 caracteres."}
        res_u = database.crear_usuario(u, p, str(rol or "Cajero"), str(nombre or u).strip()); res_ok, res_msg = (res_u if isinstance(res_u, tuple) else (bool(res_u), "Usuario creado." if res_u else "El usuario ya existe o los datos son inválidos."))
        return {"ok": bool(res_ok), "mensaje": res_msg}

    def reset_user_password(self, uid, nueva):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        if len(str(nueva or "")) < 4:
            return {"ok": False, "error": "La clave debe tener al menos 4 caracteres."}
        res_ok, res_msg = database.cambiar_clave_usuario(_safe_int(uid), str(nueva))
        return {"ok": bool(res_ok), "mensaje": res_msg}

    def change_user_role(self, uid, rol):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        res_ok, res_msg = database.cambiar_rol_usuario(_safe_int(uid), str(rol))
        return {"ok": bool(res_ok), "mensaje": res_msg}

    def delete_user(self, uid):
        ok, msg = self._require_admin()
        if not ok:
            return {"ok": False, "error": msg}
        if _safe_int(uid) == self._usuario_id():
            return {"ok": False, "error": "No puedes eliminar tu propio usuario en sesión."}
        res_ok, res_msg = database.eliminar_usuario(_safe_int(uid))
        return {"ok": bool(res_ok), "mensaje": res_msg}

    # ---- Diálogos nativos de archivo ----
    def _open_dialog(self, title, file_types):
        win = self._window_ref
        if win is None:
            return None
        try:
            import webview
            res = win.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=tuple(file_types))
            if res and len(res) > 0:
                return res[0]
        except Exception:
            pass
        return None

    def _save_dialog(self, title, save_filename, file_types):
        win = self._window_ref
        if win is None:
            return None
        try:
            import webview
            res = win.create_file_dialog(webview.SAVE_DIALOG, save_filename=save_filename, file_types=tuple(file_types))
            if isinstance(res, (list, tuple)) and res:
                return res[0]
            if isinstance(res, str) and res:
                return res
        except Exception:
            pass
        return None
