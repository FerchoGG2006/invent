import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import database

# Configuración pública por defecto de Ronda (Publishable Key — sin secretos)
DEFAULT_SUPABASE_URL = "https://msfiyykybzxpurdwvlwv.supabase.co"
DEFAULT_SUPABASE_PUBLISHABLE_KEY = "sb_publishable_b-4AotJYxuqfOOFlrFb3mA_FDKN4eVy"

# Variables globales para indicar el estado de la sincronización en la UI
estado_sincronizacion = "No configurado"
ultimo_intento = ""
ultimo_error = ""

# Claves en sistema_meta (aisladas por cada negocio local en negocios/<slug>/ronda.db)
META_ACCESS_TOKEN = "supabase.access_token"
META_REFRESH_TOKEN = "supabase.refresh_token"
META_EXPIRES_AT = "supabase.expires_at"
META_EMAIL = "supabase.email"
META_USER_ID = "supabase.user_id"
META_NEGOCIO_ID = "supabase.negocio_id"
META_ROL = "supabase.rol"


def obtener_credenciales_supabase(cfg=None):
    """Devuelve (url, key) desde la configuración local o los valores públicos por defecto de Ronda."""
    if cfg is None:
        cfg = database.obtener_configuracion() or {}
    url = str(cfg.get("supabase_url") or "").strip().rstrip("/") or DEFAULT_SUPABASE_URL
    key = str(cfg.get("supabase_key") or "").strip() or DEFAULT_SUPABASE_PUBLISHABLE_KEY
    return url, key


def _es_jwt_legado(key):
    return isinstance(key, str) and key.count(".") == 2 and key.startswith("eyJ")


def _http_json(url, method="GET", headers=None, payload=None, timeout=10):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8", errors="replace")
        if not raw.strip():
            return response.status, None
        try:
            return response.status, json.loads(raw)
        except ValueError:
            return response.status, raw


def _extraer_error_http(err):
    body = ""
    try:
        body = err.read().decode("utf-8", errors="replace")
    except Exception:
        pass
    return f"HTTP {err.code}: {body[:220]}" if body else f"HTTP {err.code}: {err.reason}"


def _guardar_sesion(data):
    access_token = str(data.get("access_token") or "")
    refresh_token = str(data.get("refresh_token") or "")
    expires_in = float(data.get("expires_in") or 3600)
    expires_at = time.time() + max(60.0, expires_in)
    user = data.get("user") or {}
    email = str(user.get("email") or database.obtener_meta(META_EMAIL, ""))
    user_id = str(user.get("id") or database.obtener_meta(META_USER_ID, ""))

    database.guardar_meta(META_ACCESS_TOKEN, access_token)
    database.guardar_meta(META_REFRESH_TOKEN, refresh_token)
    database.guardar_meta(META_EXPIRES_AT, str(expires_at))
    if email:
        database.guardar_meta(META_EMAIL, email)
    if user_id:
        database.guardar_meta(META_USER_ID, user_id)
    return access_token, user_id


def cerrar_sesion_supabase():
    """Elimina la sesión nube del negocio local activo (no guarda contraseñas)."""
    for k in (
        META_ACCESS_TOKEN,
        META_REFRESH_TOKEN,
        META_EXPIRES_AT,
        META_USER_ID,
        META_NEGOCIO_ID,
        META_ROL,
    ):
        database.eliminar_meta(k)


def obtener_estado_sesion_supabase():
    """Resumen seguro de la sesión nube actual (sin exponer tokens)."""
    email = database.obtener_meta(META_EMAIL, "")
    negocio_id = database.obtener_meta(META_NEGOCIO_ID, "")
    rol = database.obtener_meta(META_ROL, "")
    has_token = bool(database.obtener_meta(META_ACCESS_TOKEN, "") or database.obtener_meta(META_REFRESH_TOKEN, ""))
    return {
        "autenticado": has_token,
        "email": email,
        "negocio_id": negocio_id,
        "rol": rol,
        "estado": estado_sincronizacion,
        "ultimo_intento": ultimo_intento,
        "ultimo_error": ultimo_error,
    }


def _consultar_perfil_negocio(url_base, key, access_token, user_id):
    if not user_id:
        return None
    q = urllib.parse.urlencode({
        "select": "user_id,negocio_id,usuario,nombre,rol,activo",
        "user_id": f"eq.{user_id}",
        "limit": "1",
    })
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }
    _, rows = _http_json(f"{url_base}/rest/v1/perfiles_usuario?{q}", headers=headers, timeout=10)
    if isinstance(rows, list) and rows:
        row = rows[0]
        if row.get("activo") is False:
            return None
        return row
    return None


def obtener_negocio_nube(url_base, key, access_token, negocio_id):
    if not negocio_id:
        return None
    q = urllib.parse.urlencode({
        "select": "id,slug,nombre,tipo_negocio,whatsapp_dueno,lic_estado,lic_plan,lic_vence,activo",
        "id": f"eq.{negocio_id}",
        "limit": "1",
    })
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }
    _, rows = _http_json(f"{url_base.rstrip('/')}/rest/v1/negocios?{q}", headers=headers, timeout=10)
    if isinstance(rows, list) and rows:
        return rows[0]
    return None


def autenticar_login_nube(email, password, cfg=None):
    """Autentica correo/clave en Supabase Auth y obtiene perfil + negocio sin alterar la BD aún."""
    url_base, key = obtener_credenciales_supabase(cfg)
    email = str(email or "").strip().lower()
    password = str(password or "")
    if not email or not password:
        return {"ok": False, "offline": False, "auth_failed": True, "error": "Ingresa correo y contraseña."}

    try:
        headers = {
            "apikey": key,
            "Content-Type": "application/json",
        }
        if _es_jwt_legado(key):
            headers["Authorization"] = f"Bearer {key}"

        _, data = _http_json(
            f"{url_base}/auth/v1/token?grant_type=password",
            method="POST",
            headers=headers,
            payload={"email": email, "password": password},
            timeout=10,
        )
        if not isinstance(data, dict) or not data.get("access_token"):
            return {"ok": False, "offline": False, "auth_failed": True, "error": "Respuesta inválida de Supabase Auth."}

        access_token = str(data.get("access_token") or "")
        user = data.get("user") or {}
        user_id = str(user.get("id") or "")
        is_creator_meta = str((user.get("app_metadata") or {}).get("is_creator") or "").lower() == "true"

        perfil = None
        negocio = None
        try:
            perfil = _consultar_perfil_negocio(url_base, key, access_token, user_id)
            if perfil and perfil.get("negocio_id"):
                negocio = obtener_negocio_nube(url_base, key, access_token, str(perfil["negocio_id"]))
        except Exception:
            pass

        return {
            "ok": True,
            "offline": False,
            "auth_failed": False,
            "url_base": url_base,
            "key": key,
            "auth_data": data,
            "user_id": user_id,
            "email": str(user.get("email") or email).lower(),
            "is_creator": is_creator_meta or bool(perfil and perfil.get("rol") == "Creador"),
            "perfil": perfil,
            "negocio": negocio,
            "negocio_id": str((perfil or {}).get("negocio_id") or ""),
            "rol": str((perfil or {}).get("rol") or ("Creador" if is_creator_meta else "Administrador")),
        }
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            return {"ok": False, "offline": False, "auth_failed": True, "error": "Correo o contraseña incorrectos."}
        return {"ok": False, "offline": True, "auth_failed": False, "error": _extraer_error_http(e)}
    except Exception as e:
        return {"ok": False, "offline": True, "auth_failed": False, "error": str(e)}


def guardar_sesion_nube_autenticada(res_auth):
    """Persiste la sesión retornada por autenticar_login_nube() en el sistema_meta del negocio activo."""
    data = res_auth.get("auth_data") or {}
    _guardar_sesion(data)
    if res_auth.get("negocio_id"):
        database.guardar_meta(META_NEGOCIO_ID, str(res_auth["negocio_id"]))
    else:
        database.eliminar_meta(META_NEGOCIO_ID)
    if res_auth.get("rol"):
        database.guardar_meta(META_ROL, str(res_auth["rol"]))


def iniciar_sesion_supabase(url, key, email, password):
    """Inicia sesión en Supabase Auth con email/clave y vincula el negocio del perfil."""
    url_base = str(url or "").strip().rstrip("/") or DEFAULT_SUPABASE_URL
    key = str(key or "").strip() or DEFAULT_SUPABASE_PUBLISHABLE_KEY
    email = str(email or "").strip()
    password = str(password or "")

    if not email or not password:
        return False, "Ingresa correo y contraseña de tu cuenta en Supabase Auth."

    res = autenticar_login_nube(email, password, {"supabase_url": url_base, "supabase_key": key})
    if not res.get("ok"):
        if res.get("auth_failed"):
            return False, "Correo o contraseña incorrectos en Supabase Auth."
        return False, f"Error al iniciar sesión en Supabase: {res.get('error')}"

    guardar_sesion_nube_autenticada(res)
    if res.get("negocio_id"):
        return True, f"Sesión nube activa ({res.get('rol') or 'Usuario'}) · negocio vinculado."
    if res.get("is_creator"):
        return True, "Sesión Creador activa · listo para crear negocios y accesos."
    return (
        True,
        "Sesión iniciada, pero este correo aún no está asignado a un negocio en perfiles_usuario.",
    )


def _obtener_token_valido(url_base, key):
    access_token = database.obtener_meta(META_ACCESS_TOKEN, "")
    refresh_token = database.obtener_meta(META_REFRESH_TOKEN, "")
    try:
        expires_at = float(database.obtener_meta(META_EXPIRES_AT, "0") or 0)
    except ValueError:
        expires_at = 0.0

    if access_token and (expires_at - 60.0) > time.time():
        return access_token, ""

    if not refresh_token:
        return "", "Inicia sesión en Supabase para sincronizar con RLS."

    try:
        headers = {
            "apikey": key,
            "Content-Type": "application/json",
        }
        if _es_jwt_legado(key):
            headers["Authorization"] = f"Bearer {key}"

        _, data = _http_json(
            f"{url_base}/auth/v1/token?grant_type=refresh_token",
            method="POST",
            headers=headers,
            payload={"refresh_token": refresh_token},
            timeout=10,
        )
        if isinstance(data, dict) and data.get("access_token"):
            new_token, user_id = _guardar_sesion(data)
            if not database.obtener_meta(META_NEGOCIO_ID, "") and user_id:
                try:
                    perfil = _consultar_perfil_negocio(url_base, key, new_token, user_id)
                    if perfil and perfil.get("negocio_id"):
                        database.guardar_meta(META_NEGOCIO_ID, str(perfil["negocio_id"]))
                        database.guardar_meta(META_ROL, str(perfil.get("rol") or ""))
                except Exception:
                    pass
            return new_token, ""
        return "", "La sesión en Supabase expiró. Vuelve a iniciar sesión."
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            cerrar_sesion_supabase()
            return "", "La sesión en Supabase expiró. Vuelve a iniciar sesión."
        return "", _extraer_error_http(e)
    except Exception as e:
        return "", str(e)


def _headers_rest(key, access_token):
    return {
        "apikey": key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates",
    }


def _iso_local(valor):
    s = str(valor or "").strip()
    if s and "T" not in s:
        s = s.replace(" ", "T")
    return s if s else None


def iniciar_hilo_sincronizacion(app):
    """Inicia el proceso de sincronización en segundo plano."""
    from utils import panel
    threading.Thread(target=panel.loop, daemon=True, name="RondaPanel").start()
    threading.Thread(target=panel.sales_loop, daemon=True, name="RondaVentas").start()
    thread = threading.Thread(target=bucle_sincronizacion, args=(app,), daemon=True)
    thread.start()


_SYNC_LOCK = threading.Lock()


def sincronizar_todo_ahora(cfg=None):
    if not _SYNC_LOCK.acquire(blocking=False):
        return False, "Ya hay una sincronización en curso."
    try:
        return _sincronizar_todo(cfg)
    finally:
        _SYNC_LOCK.release()


def _sincronizar_todo(cfg=None):
    """Ejecuta un ciclo completo de subida (productos, ventas, clientes, turnos_caja)."""
    global estado_sincronizacion, ultimo_intento, ultimo_error
    url_base, key = obtener_credenciales_supabase(cfg)
    access_token, err_auth = _obtener_token_valido(url_base, key)
    if not access_token:
        estado_sincronizacion = "Sesión nube requerida"
        ultimo_error = err_auth
        ultimo_intento = time.strftime("%H:%M:%S")
        return False, err_auth

    negocio_id = database.obtener_meta(META_NEGOCIO_ID, "").strip()
    if not negocio_id:
        user_id = database.obtener_meta(META_USER_ID, "").strip()
        try:
            perfil = _consultar_perfil_negocio(url_base, key, access_token, user_id)
            if perfil and perfil.get("negocio_id"):
                negocio_id = str(perfil["negocio_id"])
                database.guardar_meta(META_NEGOCIO_ID, negocio_id)
                database.guardar_meta(META_ROL, str(perfil.get("rol") or ""))
        except Exception as e:
            estado_sincronizacion = "Perfil pendiente"
            ultimo_error = f"Sin vínculo en perfiles_usuario: {e}"
            ultimo_intento = time.strftime("%H:%M:%S")
            return False, ultimo_error

    if not negocio_id:
        estado_sincronizacion = "Negocio no asignado"
        ultimo_error = "Vincula este usuario a un negocio en Supabase."
        ultimo_intento = time.strftime("%H:%M:%S")
        return False, ultimo_error

    estado_sincronizacion = "Sincronizando..."
    resultados = [
        ("Productos", *sincronizar_productos(url_base, key, access_token, negocio_id)),
        ("Ventas", *sincronizar_ventas(url_base, key, access_token, negocio_id)),
        ("Clientes", *sincronizar_clientes(url_base, key, access_token, negocio_id)),
        ("Turnos", *sincronizar_turnos_caja(url_base, key, access_token, negocio_id)),
    ]
    errores = [f"{lbl}: {err}" for lbl, ok, err in resultados if not ok and err]
    ultimo_intento = time.strftime("%H:%M:%S")
    if errores:
        estado_sincronizacion = "Error de conexión"
        ultimo_error = " | ".join(errores)
        return False, ultimo_error
    estado_sincronizacion = "Sincronizado"
    ultimo_error = ""
    return True, "Sincronización completa con Supabase."


def bucle_sincronizacion(app):
    global estado_sincronizacion, ultimo_intento, ultimo_error

    while True:
        try:
            has_session = bool(
                database.obtener_meta(META_ACCESS_TOKEN, "")
                or database.obtener_meta(META_REFRESH_TOKEN, "")
            )
            if not has_session:
                estado_sincronizacion = "Sesión nube requerida"
                ultimo_error = ""
                time.sleep(30)
                continue

            ok, err = sincronizar_todo_ahora()
            if not ok and err:
                print(f"Error en sincronización: {err}")
        except Exception as e:
            estado_sincronizacion = "Error de conexión"
            ultimo_error = str(e)
            ultimo_intento = time.strftime("%H:%M:%S")
            print(f"Error en sincronización en la nube: {e}")

        time.sleep(30)


def sincronizar_productos(url_base, key, access_token=None, negocio_id=None):
    """Sincroniza todos los productos a Supabase con upsert por (negocio_id, id)."""
    try:
        if not access_token:
            access_token, err_auth = _obtener_token_valido(url_base.rstrip("/"), key)
            if not access_token:
                return False, err_auth
        negocio_id = (negocio_id or database.obtener_meta(META_NEGOCIO_ID, "")).strip()
        if not negocio_id:
            return False, "Falta negocio_id vinculado en perfiles_usuario."

        productos = database.obtener_todos_productos()
        if not productos:
            return True, ""

        payload = [
            {
                "negocio_id": negocio_id,
                "id": p[0],
                "codigo": p[1] or "",
                "nombre": p[2],
                "categoria": p[3] or "",
                "precio_venta": p[4],
                "stock": p[5],
                "stock_minimo": p[6],
            }
            for p in productos
        ]

        url = f"{url_base.rstrip('/')}/rest/v1/productos?on_conflict=negocio_id,id"
        _http_json(url, method="POST", headers=_headers_rest(key, access_token), payload=payload, timeout=12)
        return True, ""
    except urllib.error.HTTPError as e:
        return False, _extraer_error_http(e)
    except Exception as e:
        return False, str(e)


def sincronizar_ventas(url_base, key, access_token=None, negocio_id=None):
    """Sincroniza ventas no sincronizadas a Supabase con upsert por (negocio_id, id)."""
    try:
        if not access_token:
            access_token, err_auth = _obtener_token_valido(url_base.rstrip("/"), key)
            if not access_token:
                return False, err_auth
        negocio_id = (negocio_id or database.obtener_meta(META_NEGOCIO_ID, "")).strip()
        if not negocio_id:
            return False, "Falta negocio_id vinculado en perfiles_usuario."

        ruta = database.DB_NAME
        ventas = database.obtener_ventas_no_sincronizadas()
        if not ventas:
            return True, ""

        headers = _headers_rest(key, access_token)
        url = f"{url_base.rstrip('/')}/rest/v1/ventas?on_conflict=negocio_id,id"

        for indice in range(0,len(ventas),100):
            if database.DB_NAME != ruta:
                return False, "Cambió el negocio activo."
            lote = ventas[indice:indice+100]
            payload = [dict(negocio_id=negocio_id,id=v[0],codigo=v[1] or "",nombre=v[2] or "",
                            cantidad=v[3],precio_unitario=v[4],total=v[5],fecha=_iso_local(v[6]),
                            metodo_pago=v[7] or "Efectivo",descuento=v[8] or 0.0,
                            cliente_nombre=v[9] or "",impuestos=v[10] or 0.0) for v in lote]
            confirmacion = {**headers, "Prefer":"resolution=merge-duplicates,return=representation"}
            _, filas = _http_json(url+"&select=id",method="POST",headers=confirmacion,payload=payload,timeout=15)
            if not isinstance(filas,list) or {r["id"] for r in filas} != {v[0] for v in lote}:
                return False, "Supabase no confirmó todas las ventas del lote."
            if not database.confirmar_ventas(ruta,lote):
                return False, "Ventas modificadas durante el envío. Reintentando en el próximo ciclo."
        return True, ""
    except Exception as e:
        return False, str(e)


def sincronizar_clientes(url_base, key, access_token=None, negocio_id=None):
    """Sincroniza clientes locales a Supabase con upsert por (negocio_id, id)."""
    try:
        if not access_token:
            access_token, err_auth = _obtener_token_valido(url_base.rstrip("/"), key)
            if not access_token:
                return False, err_auth
        negocio_id = (negocio_id or database.obtener_meta(META_NEGOCIO_ID, "")).strip()
        if not negocio_id:
            return False, "Falta negocio_id vinculado en perfiles_usuario."

        clientes = database.obtener_clientes_sync()
        if not clientes:
            return True, ""

        payload = [
            {
                "negocio_id": negocio_id,
                "id": c[0],
                "nombre": c[1] or "",
                "telefono": c[2] or "",
                "email": c[3] or "",
            }
            for c in clientes
        ]
        url = f"{url_base.rstrip('/')}/rest/v1/clientes?on_conflict=negocio_id,id"
        _http_json(url, method="POST", headers=_headers_rest(key, access_token), payload=payload, timeout=12)
        return True, ""
    except urllib.error.HTTPError as e:
        return False, _extraer_error_http(e)
    except Exception as e:
        return False, str(e)


def sincronizar_turnos_caja(url_base, key, access_token=None, negocio_id=None):
    """Sincroniza turnos de caja locales a Supabase con upsert por (negocio_id, id)."""
    try:
        if not access_token:
            access_token, err_auth = _obtener_token_valido(url_base.rstrip("/"), key)
            if not access_token:
                return False, err_auth
        negocio_id = (negocio_id or database.obtener_meta(META_NEGOCIO_ID, "")).strip()
        if not negocio_id:
            return False, "Falta negocio_id vinculado en perfiles_usuario."

        turnos = database.obtener_turnos_caja_sync()
        if not turnos:
            return True, ""

        payload = [
            {
                "negocio_id": negocio_id,
                "id": t[0],
                "caja_id": t[1],
                "usuario_id": t[2],
                "fecha_apertura": _iso_local(t[3]),
                "fecha_cierre": _iso_local(t[4]),
                "monto_apertura": float(t[5] or 0.0),
                "monto_cierre_esperado": float(t[6] or 0.0),
                "monto_cierre_real": float(t[7] or 0.0),
                "diferencia": float(t[8] or 0.0),
                "estado": t[9] or "Abierto",
            }
            for t in turnos
        ]
        url = f"{url_base.rstrip('/')}/rest/v1/turnos_caja?on_conflict=negocio_id,id"
        _http_json(url, method="POST", headers=_headers_rest(key, access_token), payload=payload, timeout=12)
        return True, ""
    except urllib.error.HTTPError as e:
        return False, _extraer_error_http(e)
    except Exception as e:
        return False, str(e)


def descargar_datos_nube(url_base=None, key=None, access_token=None, negocio_id=None):
    """Descarga productos, ventas, clientes y turnos_caja del negocio desde Supabase hacia SQLite local."""
    cfg_url, cfg_key = obtener_credenciales_supabase()
    url_base = str(url_base or cfg_url).strip().rstrip("/")
    key = str(key or cfg_key).strip()
    if not access_token:
        access_token, err_auth = _obtener_token_valido(url_base, key)
        if not access_token:
            return False, None, err_auth
    negocio_id = str(negocio_id or database.obtener_meta(META_NEGOCIO_ID, "")).strip()
    if not negocio_id:
        return False, None, "No hay un negocio nube vinculado en este equipo."

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }
    try:
        def fetch(tabla, order_col):
            q = urllib.parse.urlencode({
                "select": "*",
                "negocio_id": f"eq.{negocio_id}",
                "order": f"{order_col}.asc",
            })
            _, rows = _http_json(f"{url_base}/rest/v1/{tabla}?{q}", headers=headers, timeout=15)
            return rows if isinstance(rows, list) else []

        prods = fetch("productos", "id")
        clientes = fetch("clientes", "id")
        ventas = fetch("ventas", "id")
        turnos = fetch("turnos_caja", "id")

        resumen = database.aplicar_pull_nube(prods, ventas, clientes, turnos)
        return True, resumen, ""
    except urllib.error.HTTPError as e:
        return False, None, _extraer_error_http(e)
    except Exception as e:
        return False, None, str(e)


def probar_conexion_supabase(url, key):
    """Prueba la URL y la Publishable Key (o Anon Key legada) contra Supabase Auth."""
    url_base = str(url or "").strip().rstrip("/") or DEFAULT_SUPABASE_URL
    key = str(key or "").strip() or DEFAULT_SUPABASE_PUBLISHABLE_KEY
    if not url_base.startswith(("https://", "http://")):
        return False, "La URL de Supabase debe iniciar con https://"
    if not key:
        return False, "Falta la clave pública (Publishable Key) de Supabase."

    try:
        headers = {"apikey": key}
        if _es_jwt_legado(key):
            headers["Authorization"] = f"Bearer {key}"

        req = urllib.request.Request(f"{url_base}/auth/v1/settings", headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status in (200, 204):
                return True, "Conexión y clave pública de Supabase verificadas."
            return False, f"Respuesta del servidor: código {response.status}"
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return False, "Error de autenticación: la clave de Supabase no es válida."
        return False, f"Error del servidor (código {e.code}): {e.reason}"
    except Exception as e:
        return False, f"Fallo al conectar: {e}"


def _slugify_negocio(nombre):
    norm = unicodedata.normalize("NFD", str(nombre or "")).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")[:40]
    return slug or f"negocio-{int(time.time())}"


def listar_negocios_nube(url_base, key):
    """Lista los negocios visibles en public.negocios según la sesión RLS actual."""
    url_base = str(url_base or "").strip().rstrip("/") or DEFAULT_SUPABASE_URL
    key = str(key or "").strip() or DEFAULT_SUPABASE_PUBLISHABLE_KEY
    access_token, err_auth = _obtener_token_valido(url_base, key)
    if not access_token:
        return False, [], err_auth

    try:
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }
        q = urllib.parse.urlencode({
            "select": "id,slug,nombre,tipo_negocio,whatsapp_dueno,lic_estado,lic_plan,lic_vence,activo",
            "order": "created_at.desc",
        })
        _, rows = _http_json(f"{url_base}/rest/v1/negocios?{q}", headers=headers, timeout=10)
        return True, rows if isinstance(rows, list) else [], ""
    except urllib.error.HTTPError as e:
        return False, [], _extraer_error_http(e)
    except Exception as e:
        return False, [], str(e)


def crear_negocio_nube(url_base, key, nombre, tipo_negocio="Estanco / Resto-bar", whatsapp_dueno="", lic_plan="Anual", lic_vence=""):
    """Crea un registro de negocio en public.negocios (requiere sesión con rol Creador)."""
    url_base = str(url_base or "").strip().rstrip("/") or DEFAULT_SUPABASE_URL
    key = str(key or "").strip() or DEFAULT_SUPABASE_PUBLISHABLE_KEY
    nombre = str(nombre or "").strip()
    if not nombre:
        return False, None, "Ingresa el nombre del negocio."

    access_token, err_auth = _obtener_token_valido(url_base, key)
    if not access_token:
        return False, None, err_auth

    payload = {
        "slug": _slugify_negocio(nombre),
        "nombre": nombre,
        "tipo_negocio": str(tipo_negocio or "Estanco / Resto-bar").strip(),
        "lic_estado": "Activa",
        "lic_plan": str(lic_plan or "Anual").strip(),
        "whatsapp_dueno": str(whatsapp_dueno or "").strip() or None,
        "lic_vence": str(lic_vence or "").strip() or None,
    }
    try:
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        _, data = _http_json(f"{url_base}/rest/v1/negocios", method="POST", headers=headers, payload=payload, timeout=12)
        created = data[0] if isinstance(data, list) and data else data
        return True, created, ""
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return False, None, "Permiso denegado: tu cuenta Auth necesita rol Creador en Supabase."
        if e.code == 409:
            return False, None, f"Ya existe un negocio con nombre similar a '{nombre}' en Supabase. Selecciónalo en la lista."
        return False, None, _extraer_error_http(e)
    except Exception as e:
        return False, None, str(e)


def subir_datos_negocio_a_nube(url_base, key, negocio_id, datos, access_token=None, batch_size=200):
    """Sube productos, clientes, ventas y turnos_caja de un dict leído de SQLite local a Supabase."""
    url_base = str(url_base or "").strip().rstrip("/") or DEFAULT_SUPABASE_URL
    key = str(key or "").strip() or DEFAULT_SUPABASE_PUBLISHABLE_KEY
    negocio_id = str(negocio_id or "").strip()
    if not negocio_id:
        return False, {"productos": 0, "clientes": 0, "ventas": 0, "turnos_caja": 0}, "Falta negocio_id en Supabase."

    if not access_token:
        access_token, err_auth = _obtener_token_valido(url_base, key)
        if not access_token:
            return False, {"productos": 0, "clientes": 0, "ventas": 0, "turnos_caja": 0}, err_auth

    headers = _headers_rest(key, access_token)
    counts = {"productos": 0, "clientes": 0, "ventas": 0, "turnos_caja": 0}
    errores = []

    def _push_batches(tabla, rows_payload):
        enviados = 0
        url = f"{url_base}/rest/v1/{tabla}?on_conflict=negocio_id,id"
        for i in range(0, len(rows_payload), max(1, int(batch_size))):
            lote = rows_payload[i : i + max(1, int(batch_size))]
            _http_json(url, method="POST", headers=headers, payload=lote, timeout=20)
            enviados += len(lote)
        return enviados

    prods = [
        {
            "negocio_id": negocio_id,
            "id": int(p[0]),
            "codigo": str(p[1] or ""),
            "nombre": str(p[2] or f"Producto #{p[0]}"),
            "categoria": str(p[3] or ""),
            "precio_venta": float(p[4] or 0.0),
            "stock": int(p[5] or 0),
            "stock_minimo": int(p[6] or 0),
        }
        for p in (datos or {}).get("productos") or []
    ]
    clientes = [
        {
            "negocio_id": negocio_id,
            "id": int(c[0]),
            "nombre": str(c[1] or f"Cliente #{c[0]}"),
            "telefono": str(c[2] or ""),
            "email": str(c[3] or ""),
        }
        for c in (datos or {}).get("clientes") or []
    ]
    ventas = [
        {
            "negocio_id": negocio_id,
            "id": int(v[0]),
            "codigo": str(v[1] or ""),
            "nombre": str(v[2] or f"Venta #{v[0]}"),
            "cantidad": int(v[3] or 0),
            "precio_unitario": float(v[4] or 0.0),
            "total": float(v[5] or 0.0),
            "fecha": _iso_local(v[6]),
            "metodo_pago": str(v[7] or "Efectivo"),
            "descuento": float(v[8] or 0.0),
            "cliente_nombre": str(v[9] or ""),
            "impuestos": float(v[10] or 0.0),
        }
        for v in (datos or {}).get("ventas") or []
    ]
    turnos = [
        {
            "negocio_id": negocio_id,
            "id": int(t[0]),
            "caja_id": t[1],
            "usuario_id": t[2],
            "fecha_apertura": _iso_local(t[3]),
            "fecha_cierre": _iso_local(t[4]),
            "monto_apertura": float(t[5] or 0.0),
            "monto_cierre_esperado": float(t[6] or 0.0),
            "monto_cierre_real": float(t[7] or 0.0),
            "diferencia": float(t[8] or 0.0),
            "estado": str(t[9] or "Abierto"),
        }
        for t in (datos or {}).get("turnos_caja") or []
    ]

    for tabla, payload in (
        ("productos", prods),
        ("clientes", clientes),
        ("ventas", ventas),
        ("turnos_caja", turnos),
    ):
        if not payload:
            continue
        try:
            counts[tabla] = _push_batches(tabla, payload)
        except urllib.error.HTTPError as e:
            errores.append(f"{tabla}: {_extraer_error_http(e)}")
        except Exception as e:
            errores.append(f"{tabla}: {e}")

    if errores:
        return False, counts, " | ".join(errores)
    return True, counts, ""


def _invocar_edge_provision(url_base, key, payload):
    """Invoca la Edge Function `ronda-provision` con el JWT del usuario Creador."""
    url_base = str(url_base or "").strip().rstrip("/") or DEFAULT_SUPABASE_URL
    key = str(key or "").strip() or DEFAULT_SUPABASE_PUBLISHABLE_KEY

    access_token, err_auth = _obtener_token_valido(url_base, key)
    if not access_token:
        return False, None, err_auth

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    url = f"{url_base}/functions/v1/ronda-provision"
    try:
        _, data = _http_json(url, method="POST", headers=headers, payload=payload, timeout=18)
        if isinstance(data, dict) and data.get("ok"):
            return True, data, ""
        err_msg = data.get("error") if isinstance(data, dict) else "Respuesta inesperada de ronda-provision."
        return False, data if isinstance(data, dict) else None, str(err_msg)
    except urllib.error.HTTPError as e:
        raw = ""
        try:
            raw = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        if e.code == 404:
            return (
                False,
                None,
                "Falta desplegar la Edge Function 'ronda-provision' en Supabase Dashboard → Edge Functions.",
            )
        try:
            parsed = json.loads(raw) if raw else {}
            if isinstance(parsed, dict) and parsed.get("error"):
                return False, None, str(parsed["error"])
        except ValueError:
            pass
        return False, None, f"HTTP {e.code}: {raw[:220]}" if raw else f"HTTP {e.code}: {e.reason}"
    except Exception as e:
        return False, None, str(e)


def provisionar_negocio_y_usuario_nube(
    url_base,
    key,
    email,
    password,
    rol="Administrador",
    usuario="",
    nombre="",
    negocio_id="",
    negocio_nombre="",
    tipo_negocio="Estanco / Resto-bar",
    lic_plan="Anual",
    lic_vence="",
    whatsapp_dueno="",
):
    """Crea un negocio (opcional) + usuario Auth confirmado + perfiles_usuario vía Edge Function."""
    payload = {
        "action": "create_usuario" if negocio_id else "create_negocio_y_usuario",
        "email": str(email or "").strip().lower(),
        "password": str(password or ""),
        "rol": str(rol or "Administrador").strip(),
        "usuario": str(usuario or "").strip(),
        "nombre": str(nombre or "").strip(),
        "negocio_id": str(negocio_id or "").strip(),
        "negocio_nombre": str(negocio_nombre or "").strip(),
        "tipo_negocio": str(tipo_negocio or "Estanco / Resto-bar").strip(),
        "lic_plan": str(lic_plan or "Anual").strip(),
        "lic_vence": str(lic_vence or "").strip(),
        "whatsapp_dueno": str(whatsapp_dueno or "").strip(),
    }
    return _invocar_edge_provision(url_base, key, payload)


def listar_usuarios_nube(url_base, key, negocio_id=""):
    """Lista los usuarios Auth vinculados en perfiles_usuario (solo Creador)."""
    ok, data, err = _invocar_edge_provision(
        url_base,
        key,
        {"action": "list_usuarios", "negocio_id": str(negocio_id or "").strip()},
    )
    if not ok:
        return False, [], err
    rows = data.get("usuarios") if isinstance(data, dict) else []
    return True, rows if isinstance(rows, list) else [], ""
