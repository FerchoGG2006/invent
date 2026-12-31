"""
Ronda v2.0.0 — Control para Estancos y Resto-bares.
Arquitectura híbrida:
  - Backend 100% Python (SQLite local, licencias HMAC, ESC/POS, PDF, sync).
  - Interfaz GPU acelerada a 60 FPS en Microsoft Edge WebView2 (pywebview).
"""
import ctypes
import json
import os
import shutil
import sys
import tempfile
import time
import traceback

from utils import py_hotupdate
from utils.updater import APP_VERSION, limpiar_instaladores_descargados

database = None
LocalAssetServer = None
RondaAPI = None
branding = None
licensing = None
sync = None


def _cargar_backend(permitir_hotupdate=True):
    """Carga database/api_bridge/utils.* aplicando el parche Python verificado si existe, con rollback automático."""
    global database, LocalAssetServer, RondaAPI, branding, licensing, sync
    overlay_activo = False
    if permitir_hotupdate and getattr(sys, "frozen", False):
        bundled_root = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        try:
            overlay_activo, _py_ver = py_hotupdate.preparar_backend_al_arrancar(
                bundled_root=bundled_root,
                exe_version=APP_VERSION,
                max_wait=2.5,
            )
        except Exception:
            overlay_activo = False

    try:
        import database as _db
        from api_bridge import LocalAssetServer as _srv, RondaAPI as _api
        from utils import branding as _branding, licensing as _licensing, sync as _sync
    except Exception as exc:
        if overlay_activo:
            py_hotupdate.rollback_y_desactivar(reason=f"error_import:{type(exc).__name__}: {exc}")
            import database as _db
            from api_bridge import LocalAssetServer as _srv, RondaAPI as _api
            from utils import branding as _branding, licensing as _licensing, sync as _sync
        else:
            raise

    database = _db
    LocalAssetServer = _srv
    RondaAPI = _api
    branding = _branding
    licensing = _licensing
    sync = _sync
    return overlay_activo


def _limpiar_mark_of_the_web():
    """Elimina el stream NTFS :Zone.Identifier que Windows añade al extraer ZIPs descargados (evita bloqueo de Python.Runtime.dll por .NET)."""
    if not sys.platform.startswith("win") or not getattr(sys, "frozen", False):
        return
    raices = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        raices.append(meipass)
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    if exe_dir not in raices:
        raices.append(exe_dir)

    visitados = set()
    for raiz in raices:
        if not os.path.isdir(raiz):
            continue
        for dirpath, _dirnames, filenames in os.walk(raiz):
            for fname in filenames:
                if not fname.lower().endswith((".dll", ".pyd", ".exe")):
                    continue
                fpath = os.path.join(dirpath, fname)
                norm = os.path.normcase(os.path.abspath(fpath))
                if norm in visitados:
                    continue
                visitados.add(norm)
                try:
                    os.remove(fpath + ":Zone.Identifier")
                except OSError:
                    pass


def _reportar_error_fatal(tb_texto):
    try:
        if database is not None:
            data_dir = os.path.dirname(os.path.abspath(database.obtener_ruta_db()))
        else:
            data_dir = py_hotupdate.get_data_dir()
        os.makedirs(data_dir, exist_ok=True)
        log_path = os.path.join(data_dir, "crash.log")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("\n" + "=" * 60 + "\n")
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
            f.write(tb_texto + "\n")
    except Exception:
        pass
    print(tb_texto, file=sys.stderr)
    if sys.platform.startswith("win") and "--smoke-test" not in sys.argv and "--capture-screenshots" not in sys.argv:
        try:
            lineas = [ln.strip() for ln in (tb_texto or "").splitlines() if ln.strip()]
            resumen = lineas[-1][:220] if lineas else "Error desconocido"
            ctypes.windll.user32.MessageBoxW(
                0,
                f"Ronda encontró un error inesperado al iniciar.\n\n"
                f"Detalle: {resumen}\n\n"
                "Revisa el archivo %APPDATA%\\Ronda\\crash.log o contacta soporte.",
                "Ronda — Error al iniciar",
                0x10,
            )
        except Exception:
            pass


def _verificar_y_migrar_datos():
    """Migra bases de datos y fotos de versiones anteriores (1.x) sin pérdida de datos."""
    if not getattr(sys, "frozen", False):
        return
    db_dest_path = database.DB_NAME
    if os.path.exists(db_dest_path):
        return
    exe_dir = os.path.dirname(sys.executable)
    cwd_dir = os.getcwd()
    posibles = [
        os.path.join(exe_dir, "ronda.db"),
        os.path.join(cwd_dir, "ronda.db"),
        os.path.join(exe_dir, "inventario_pos.db"),
        os.path.join(cwd_dir, "inventario_pos.db"),
        os.path.join(exe_dir, "inventario_barberia.db"),
        os.path.join(cwd_dir, "inventario_barberia.db"),
    ]
    for src in posibles:
        if os.path.exists(src) and os.path.abspath(src) != os.path.abspath(db_dest_path):
            try:
                os.makedirs(os.path.dirname(db_dest_path), exist_ok=True)
                shutil.copy2(src, db_dest_path)
                img_src = os.path.join(os.path.dirname(src), "imagenes_productos")
                if os.path.isdir(img_src):
                    img_dst = os.path.join(os.path.dirname(db_dest_path), "imagenes_productos")
                    shutil.copytree(img_src, img_dst, dirs_exist_ok=True)
                return
            except Exception as e:
                print(f"Aviso en migración silenciosa: {e}")


def _eval_async(window, js_promise_expr, timeout=15.0):
    """Ejecuta una expresión JS que puede devolver una Promise sin depender de async evaluate_js."""
    token = f"__r_{int(time.time() * 1000000)}"
    wrapper = (
        f"window['{token}'] = {{done: false, val: null, err: null}};"
        f"Promise.resolve().then(() => ({js_promise_expr}))"
        f".then(v => {{ window['{token}'] = {{done: true, val: v, err: null}}; }})"
        f".catch(e => {{ window['{token}'] = {{done: true, val: null, err: String(e && e.message || e)}}; }});"
        "true;"
    )
    window.evaluate_js(wrapper)
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = window.evaluate_js(f"window['{token}']")
        if isinstance(res, dict) and res.get("done"):
            window.evaluate_js(f"delete window['{token}'];")
            if res.get("err"):
                raise RuntimeError(f"JS error: {res['err']}")
            return res.get("val")
        time.sleep(0.05)
    raise TimeoutError(f"Timeout evaluando JS: {js_promise_expr[:80]}")


def _is_uniform_image(img):
    extrema = img.convert("RGB").getextrema()
    return all((lo == hi) for lo, hi in extrema)


def _capturar_win32_hwnd(hwnd):
    """Captura HWND de WebView2 usando PrintWindow(PW_RENDERFULLCONTENT=2) y respaldo ImageGrab."""
    import ctypes.wintypes as wt
    from PIL import Image, ImageGrab

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w = max(1, rect.right - rect.left)
    h = max(1, rect.bottom - rect.top)

    try:
        hwnd_dc = user32.GetWindowDC(hwnd)
        mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
        bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
        old = gdi32.SelectObject(mem_dc, bmp)
        ok = user32.PrintWindow(hwnd, mem_dc, 2)  # PW_RENDERFULLCONTENT

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", ctypes.c_uint32),
                ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32),
            ]

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = w
        bmi.biHeight = -h
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
        gdi32.SelectObject(mem_dc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hwnd_dc)

        if ok:
            img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
            if not _is_uniform_image(img):
                return img
    except Exception as e:
        print(f"[WARN] PrintWindow falló: {e}")

    # Respaldo directo de pantalla (para capas DirectComposition en WebView2)
    try:
        img = ImageGrab.grab(bbox=(max(0, rect.left), max(0, rect.top), rect.right, rect.bottom), all_screens=True)
        return img
    except Exception as e:
        print(f"[WARN] ImageGrab falló: {e}")
    return None


def _capturar_ventana_webview(title, ruta_png):
    time.sleep(0.38)
    if not sys.platform.startswith("win"):
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            print(f"[WARN] No se encontró HWND para '{title}'")
            return False
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.12)
        img = _capturar_win32_hwnd(hwnd)
        if img is not None:
            img.save(ruta_png)
            return True
    except Exception as e:
        print(f"[WARN] Error capturando {ruta_png}: {e}")
    return False


def _poblar_datos_demo():
    """Activa BD temporal y siembra catálogo + ventas + mesa + fiado + turno para smoke test y capturas."""
    gen = licensing.generar_codigo_activacion("Anual")
    code = gen[0] if isinstance(gen, (tuple, list)) else (gen["codigo"] if isinstance(gen, dict) else str(gen))
    ok, msg = licensing.activar_local_con_codigo(
        code,
        nombre_local="Estanco La 23",
        tipo_negocio="Estanco / Resto-bar",
        whatsapp_dueno="3001234567",
        admin_usuario="admin",
        admin_clave="password123",
        cargar_catalogo=True,
    )
    assert ok, f"Fallo activando BD de prueba: {msg}"
    database.crear_usuario("cajero", "1111", "Cajero", "Cajero Turno")

    admin_u = database.verificar_usuario("admin", "password123")
    uid = admin_u["id"] if isinstance(admin_u, dict) else admin_u[0]
    database.abrir_turno_caja(uid, 150000.0)

    prods = database.obtener_productos("")
    assert len(prods) >= 5, "La plantilla bar debe cargar al menos 5 productos"

    def _find(sub):
        for p in prods:
            if sub.lower() in p[2].lower():
                return p
        return prods[0]

    p_club = _find("Club Colombia")
    p_agua = _find("Agua Cristal")
    p_coca = _find("Coca-Cola")
    p_aguar = _find("Aguardiente")

    # Sembrar 2 ventas de días distintos para Analíticas + Historial + Fiado
    database.procesar_venta_carrito(
        [{"id": p_club[0], "codigo": p_club[1], "nombre": p_club[2], "precio": float(p_club[5]), "cantidad": 3, "nota": ""}],
        "Efectivo",
        usuario_id=uid,
    )
    database.procesar_venta_carrito(
        [{"id": p_coca[0], "codigo": p_coca[1], "nombre": p_coca[2], "precio": float(p_coca[5]), "cantidad": 2, "nota": ""}],
        "Nequi",
        usuario_id=uid,
    )
    database.procesar_venta_carrito(
        [{"id": p_aguar[0], "codigo": p_aguar[1], "nombre": p_aguar[2], "precio": float(p_aguar[5]), "cantidad": 1, "nota": ""}],
        "Fiado",
        cliente_nombre="Carlos Restrepo",
        cliente_telefono="3009876543",
        usuario_id=uid,
    )
    database.procesar_venta_carrito(
        [{"id": p_agua[0], "codigo": p_agua[1], "nombre": p_agua[2], "precio": float(p_agua[5]), "cantidad": 4, "nota": ""}],
        "Datáfono",
        usuario_id=uid,
    )

    # Backdate 2 ventas de muestra para mostrar curva multi-día real en Analíticas
    try:
        import sqlite3
        with sqlite3.connect(database.DB_NAME) as conn:
            rows = conn.execute("SELECT id FROM ventas ORDER BY id ASC").fetchall()
            if len(rows) >= 4:
                conn.execute("UPDATE ventas SET fecha = datetime('now', '-2 days', 'localtime') WHERE id = ?", (rows[0][0],))
                conn.execute("UPDATE ventas SET fecha = datetime('now', '-1 days', 'localtime') WHERE id = ?", (rows[1][0],))
                conn.commit()
    except Exception:
        pass

    # Sembrar gasto en turno y proveedor + mesa ocupada
    t = database.obtener_turno_abierto()
    if t:
        database.registrar_movimiento_caja(t[0], "Egreso", 18000, "Hielo adicional barra", "Efectivo")
    database.insertar_proveedor("Distribuidora Central", "Luis Gómez", "3015551212", "ventas@central.co", "Cra 15 #22-10", "Entrega martes y viernes")
    mesas = database.obtener_mesas("Todas")
    if mesas:
        database.abrir_mesa(mesas[0]["id"], cliente_nombre="Mesa Amigos", mesero="Administrador")
        database.agregar_item_mesa(mesas[0]["id"], p_club[0], p_club[1], p_club[2], float(p_club[5]), 4, "Bien frías")
        database.agregar_item_mesa(mesas[0]["id"], p_coca[0], p_coca[1], p_coca[2], float(p_coca[5]), 1, "")


def _ejecutar_app(smoke_test=False, capture_dir=None):
    title = "Ronda — Estancos y Resto-bares"
    overlay_activo = _cargar_backend(permitir_hotupdate=not (smoke_test or capture_dir))
    tmp_db = None
    orig_db = database.DB_NAME

    if smoke_test or capture_dir:
        fd, tmp_db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.remove(tmp_db)
        database.DB_NAME = tmp_db
        database.init_db()
        if capture_dir:
            os.makedirs(capture_dir, exist_ok=True)
    else:
        _verificar_y_migrar_datos()
        try:
            limpiar_instaladores_descargados()
        except Exception:
            pass
        try:
            database.init_db()
        except Exception as exc:
            if overlay_activo:
                py_hotupdate.rollback_y_desactivar(reason=f"error_init_db:{type(exc).__name__}: {exc}")
                overlay_activo = _cargar_backend(permitir_hotupdate=False)
                database.init_db()
            else:
                raise
        try:
            from api_bridge import _base_resource_dir
            from utils import ui_hotupdate
            ui_hotupdate.actualizar_al_arrancar(os.path.join(_base_resource_dir(), "ui"), max_wait=1.8)
        except Exception:
            pass

    server = LocalAssetServer()
    base_url = server.start()
    api = RondaAPI()

    window = webview.create_window(
        title,
        url=base_url + "/",
        js_api=api,
        width=1366,
        height=768,
        min_size=(840, 560),
        background_color="#101114",
        text_select=True,
    )
    api.attach_window(window)
    if overlay_activo:
        try:
            window.events.loaded += lambda: py_hotupdate.marcar_arranque_ok()
        except Exception:
            py_hotupdate.marcar_arranque_ok()

    result = {"code": 0}

    def _run_smoke():
        try:
            # Esperar a que la SPA esté lista
            deadline = time.time() + 25.0
            ready = False
            while time.time() < deadline:
                try:
                    if window.evaluate_js("Boolean(window.__RONDA_READY__)"):
                        ready = True
                        break
                except Exception:
                    pass
                time.sleep(0.1)
            assert ready, "La interfaz WebView2 no reportó __RONDA_READY__ en 25s"

            # Sembrar datos de prueba (licencia activa + usuarios + catálogo + ventas + mesa)
            _poblar_datos_demo()
            _eval_async(window, "window.__RONDA_TEST__.reloadBootstrap()")
            time.sleep(0.25)

            if capture_dir:
                _capturar_ventana_webview(title, os.path.join(capture_dir, "01_login_light.png"))
                _eval_async(window, "window.__RONDA_TEST__.setTheme('dark')")
                _capturar_ventana_webview(title, os.path.join(capture_dir, "02_login_dark.png"))
                _eval_async(window, "window.__RONDA_TEST__.setTheme('light')")

            # Iniciar sesión como Admin
            login_res = _eval_async(window, "window.__RONDA_TEST__.loginAs('admin', 'password123')")
            assert login_res and login_res.get("ok"), f"Login admin falló: {login_res}"
            time.sleep(0.3)

            # Prueba oficial de aceptación 00-AGENTE.md:
            # 2 x $6.500 + $3.500 + $9.000 = $25.500 -> cambiar tema -> -1 cerveza -> $19.000
            t1 = _eval_async(
                window,
                "window.__RONDA_TEST__.seedCartFromNames([['Club Colombia', 2], ['Agua Cristal', 1], ['Coca-Cola', 1]])",
            )
            assert abs(float(t1["total"]) - 25500.0) < 1.0, f"Total esperado $25.500, obtenido {t1}"

            if capture_dir:
                _capturar_ventana_webview(title, os.path.join(capture_dir, "03_venta_rapida_light_1366.png"))

            _eval_async(window, "window.__RONDA_TEST__.setTheme('dark')")
            st_dark = window.evaluate_js("window.__RONDA_TEST__.getState()")
            assert abs(float(st_dark["cartTotal"]) - 25500.0) < 1.0, "Cambiar a modo noche no debe reiniciar el carrito"
            if capture_dir:
                _capturar_ventana_webview(title, os.path.join(capture_dir, "04_venta_rapida_dark_1366.png"))

            _eval_async(window, "window.__RONDA_TEST__.setTheme('light')")
            t2 = _eval_async(window, "window.__RONDA_TEST__.decFirstCartItem()")
            assert abs(float(t2["total"]) - 19000.0) < 1.0, f"Tras quitar 1 cerveza esperado $19.000, obtenido {t2}"

            # Benchmark real de cambio de categoría en WebView2 GPU
            bench = _eval_async(window, "window.__RONDA_TEST__.benchCategorySwitch()", timeout=20.0)
            print(f"BENCH_WEBVIEW_CAT_AVG_MS={bench['avgMs']} (switches={bench['switches']})")

            # Modal de cobro
            window.evaluate_js("window.__RONDA_TEST__.openCheckout()")
            time.sleep(0.25)
            if capture_dir:
                _capturar_ventana_webview(title, os.path.join(capture_dir, "15_cobro_modal_light.png"))
            window.evaluate_js("window.__RONDA_TEST__.closeModal()")

            # Prueba de estrés: 50 líneas en carrito
            stress_tot = window.evaluate_js("window.__RONDA_TEST__.seedStressCart(50)")
            assert abs(float(stress_tot) - 50000.0) < 0.01
            if capture_dir:
                _capturar_ventana_webview(title, os.path.join(capture_dir, "16_venta_rapida_carrito_scroll.png"))

            # Vista compacta 1024x768
            if capture_dir:
                window.resize(1024, 720)
                time.sleep(0.35)
                _capturar_ventana_webview(title, os.path.join(capture_dir, "13_venta_rapida_compact_1024.png"))
                window.resize(1366, 768)
                time.sleep(0.25)

            # Recorrer TODAS las demás vistas (Light y Dark)
            vistas = [
                ("mesas", "05_mesas_light.png", "05_mesas_dark.png"),
                ("caja", "06_caja_light.png", "06_caja_dark.png"),
                ("creditos", "07_creditos_light.png", "07_creditos_dark.png"),
                ("inventario", "08_inventario_light.png", "14_inventario_dark.png"),
                ("historial", "09_historial_light.png", "09_historial_dark.png"),
                ("proveedores", "10_proveedores_light.png", "10_proveedores_dark.png"),
                ("analiticas", "11_analiticas_light.png", "12_analiticas_dark.png"),
                ("ajustes", "17_ajustes_light.png", None),
            ]
            for vkey, f_light, f_dark in vistas:
                _eval_async(window, f"window.__RONDA_TEST__.switchView('{vkey}')")
                if capture_dir and f_light:
                    _capturar_ventana_webview(title, os.path.join(capture_dir, f_light))

            if capture_dir:
                _eval_async(window, "window.__RONDA_TEST__.setTheme('dark')")
                for vkey, _fl, f_dark in vistas:
                    if not f_dark:
                        continue
                    _eval_async(window, f"window.__RONDA_TEST__.switchView('{vkey}')")
                    _capturar_ventana_webview(title, os.path.join(capture_dir, f_dark))
                _eval_async(window, "window.__RONDA_TEST__.setTheme('light')")

            # Verificar permisos restringidos para Cajero
            caj = _eval_async(window, "window.__RONDA_TEST__.loginAs('cajero', '1111')")
            assert caj and caj.get("ok")
            st_caj = window.evaluate_js("window.__RONDA_TEST__.getState()")
            assert st_caj["esAdmin"] is False, "El usuario cajero no debe tener permisos de Admin"

            _eval_async(window, "window.__RONDA_TEST__.logoutToLogin()")
            print("SMOKE_TEST_OK")
        except Exception:
            traceback.print_exc()
            result["code"] = 1
        finally:
            try:
                window.destroy()
            except Exception:
                pass

    if not (smoke_test or capture_dir):
        sync.iniciar_hilo_sincronizacion(None)

    start_kwargs = {}
    if sys.platform.startswith("win"):
        start_kwargs["gui"] = "edgechromium"
    icon_path = branding.obtener_ruta_asset("logo.ico" if sys.platform.startswith("win") else "logo.png")
    if os.path.exists(icon_path):
        start_kwargs["icon"] = icon_path

    try:
        if smoke_test or capture_dir:
            webview.start(_run_smoke, **start_kwargs)
        else:
            webview.start(**start_kwargs)
    finally:
        server.stop()
        if tmp_db:
            database.DB_NAME = orig_db
            for clean in (tmp_db, os.path.join(os.path.dirname(tmp_db), "remembered_login.json")):
                if os.path.exists(clean):
                    try:
                        os.remove(clean)
                    except OSError:
                        pass

    return result["code"]


if __name__ == "__main__":
    try:
        _limpiar_mark_of_the_web()
        import webview

        capture_out = None
        smoke_flag = "--smoke-test" in sys.argv
        if "--capture-screenshots" in sys.argv:
            idx = sys.argv.index("--capture-screenshots")
            capture_out = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "screenshots_out"
            smoke_flag = True

        exit_code = _ejecutar_app(smoke_test=smoke_flag, capture_dir=capture_out)
        sys.exit(exit_code)
    except Exception:
        _reportar_error_fatal(traceback.format_exc())
        sys.exit(1)
