import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import database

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
        return "", ""
    q = urllib.parse.urlencode({
        "select": "negocio_id,rol,activo",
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
            return "", ""
        return str(row.get("negocio_id") or ""), str(row.get("rol") or "")
    return "", ""


def iniciar_sesion_supabase(url, key, email, password):
    """Inicia sesión en Supabase Auth con email/clave y vincula el negocio del perfil."""
    url_base = str(url or "").strip().rstrip("/")
    key = str(key or "").strip()
    email = str(email or "").strip()
    password = str(password or "")

    if not url_base or not key:
        return False, "Configura primero la URL y la Publishable Key de Supabase."
    if not email or not password:
        return False, "Ingresa correo y contraseña de tu cuenta en Supabase Auth."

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
            timeout=12,
        )
        if not isinstance(data, dict) or not data.get("access_token"):
            return False, "Supabase no devolvió un token de sesión válido."

        access_token, user_id = _guardar_sesion(data)
        try:
            negocio_id, rol = _consultar_perfil_negocio(url_base, key, access_token, user_id)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return (
                    True,
                    "Sesión iniciada, pero falta aplicar supabase_ronda_multinegocio.sql en Supabase.",
                )
            return True, f"Sesión iniciada, pero no se pudo leer tu perfil ({_extraer_error_http(e)})."

        if negocio_id:
            database.guardar_meta(META_NEGOCIO_ID, negocio_id)
            database.guardar_meta(META_ROL, rol)
            return True, f"Sesión nube activa ({rol or 'Usuario'}) · negocio vinculado."
        database.eliminar_meta(META_NEGOCIO_ID)
        return (
            True,
            "Sesión iniciada, pero este correo aún no está asignado a un negocio en perfiles_usuario.",
        )
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            return False, "Correo o contraseña incorrectos en Supabase Auth."
        return False, _extraer_error_http(e)
    except Exception as e:
        return False, f"Error al iniciar sesión en Supabase: {e}"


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
                    negocio_id, rol = _consultar_perfil_negocio(url_base, key, new_token, user_id)
                    if negocio_id:
                        database.guardar_meta(META_NEGOCIO_ID, negocio_id)
                        database.guardar_meta(META_ROL, rol)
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


def iniciar_hilo_sincronizacion(app):
    """Inicia el proceso de sincronización en segundo plano."""
    thread = threading.Thread(target=bucle_sincronizacion, args=(app,), daemon=True)
    thread.start()


def bucle_sincronizacion(app):
    global estado_sincronizacion, ultimo_intento, ultimo_error

    while True:
        try:
            config = database.obtener_configuracion()
            if not config or not config.get("supabase_url") or not config.get("supabase_key"):
                estado_sincronizacion = "No configurado"
                ultimo_error = ""
                time.sleep(30)
                continue

            url_base = config["supabase_url"].rstrip("/")
            key = config["supabase_key"].strip()

            access_token, err_auth = _obtener_token_valido(url_base, key)
            if not access_token:
                estado_sincronizacion = "Sesión nube requerida"
                ultimo_error = err_auth
                ultimo_intento = time.strftime("%H:%M:%S")
                time.sleep(30)
                continue

            negocio_id = database.obtener_meta(META_NEGOCIO_ID, "").strip()
            if not negocio_id:
                user_id = database.obtener_meta(META_USER_ID, "").strip()
                try:
                    negocio_id, rol = _consultar_perfil_negocio(url_base, key, access_token, user_id)
                    if negocio_id:
                        database.guardar_meta(META_NEGOCIO_ID, negocio_id)
                        database.guardar_meta(META_ROL, rol)
                except Exception as e:
                    estado_sincronizacion = "Perfil pendiente"
                    ultimo_error = f"Sin vínculo en perfiles_usuario: {e}"
                    ultimo_intento = time.strftime("%H:%M:%S")
                    time.sleep(30)
                    continue

            if not negocio_id:
                estado_sincronizacion = "Negocio no asignado"
                ultimo_error = "Vincula este usuario en public.perfiles_usuario."
                ultimo_intento = time.strftime("%H:%M:%S")
                time.sleep(30)
                continue

            estado_sincronizacion = "Sincronizando..."

            # 1. Sincronizar Productos (Upsert aislado por negocio_id + id)
            exito_prod, err_prod = sincronizar_productos(url_base, key, access_token, negocio_id)

            # 2. Sincronizar Ventas (Subir las que tengan sincronizado = 0)
            exito_ventas, err_ventas = sincronizar_ventas(url_base, key, access_token, negocio_id)

            if exito_prod and exito_ventas:
                estado_sincronizacion = "Sincronizado"
                ultimo_error = ""
            else:
                errores = []
                if not exito_prod and err_prod:
                    errores.append(f"Productos: {err_prod}")
                if not exito_ventas and err_ventas:
                    errores.append(f"Ventas: {err_ventas}")
                estado_sincronizacion = "Error de conexión"
                ultimo_error = " | ".join(errores)
                print(f"Error en sincronización: {ultimo_error}")

            ultimo_intento = time.strftime("%H:%M:%S")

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

        ventas = database.obtener_ventas_no_sincronizadas()
        if not ventas:
            return True, ""

        headers = _headers_rest(key, access_token)
        url = f"{url_base.rstrip('/')}/rest/v1/ventas?on_conflict=negocio_id,id"
        errores_ventas = []

        for v in ventas:
            try:
                fecha_str = v[6] or ""
                if fecha_str and "T" not in fecha_str:
                    fecha_str = fecha_str.replace(" ", "T")

                payload = {
                    "negocio_id": negocio_id,
                    "id": v[0],
                    "codigo": v[1] or "",
                    "nombre": v[2] or "",
                    "cantidad": v[3],
                    "precio_unitario": v[4],
                    "total": v[5],
                    "fecha": fecha_str if fecha_str else None,
                    "metodo_pago": v[7] or "Efectivo",
                    "descuento": v[8] or 0.0,
                    "cliente_nombre": v[9] or "",
                    "impuestos": v[10] or 0.0,
                }

                _http_json(url, method="POST", headers=headers, payload=payload, timeout=10)
                database.marcar_venta_sincronizada(v[0])
            except urllib.error.HTTPError as e:
                body = ""
                try:
                    body = e.read().decode("utf-8", errors="replace")
                except Exception:
                    pass
                # Solo considerar sincronizada si ya existe (409/23505), nunca en 401/403
                if e.code == 409 or "23505" in body:
                    database.marcar_venta_sincronizada(v[0])
                else:
                    errores_ventas.append(f"Venta {v[0]}: HTTP {e.code} - {body[:100]}")
            except Exception as e:
                errores_ventas.append(f"Venta {v[0]}: {e}")

        if errores_ventas:
            return False, "; ".join(errores_ventas[:3])
        return True, ""
    except Exception as e:
        return False, str(e)


def probar_conexion_supabase(url, key):
    """Prueba la URL y la Publishable Key (o Anon Key legada) contra Supabase Auth."""
    url_base = str(url or "").strip().rstrip("/")
    key = str(key or "").strip()
    if not url_base.startswith(("https://", "http://")):
        return False, "La URL de Supabase debe iniciar con https://"
    if not key:
        return False, "Falta la clave pública (Publishable Key) de Supabase."

    try:
        headers = {"apikey": key}
        if _es_jwt_legado(key):
            headers["Authorization"] = f"Bearer {key}"

        # /auth/v1/settings sí valida la apikey (a diferencia de /auth/v1/health)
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
    import re
    import unicodedata

    norm = unicodedata.normalize("NFD", str(nombre or "")).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")[:40]
    return slug or f"negocio-{int(time.time())}"


def listar_negocios_nube(url_base, key):
    """Lista los negocios visibles en public.negocios según la sesión RLS actual."""
    url_base = str(url_base or "").strip().rstrip("/")
    key = str(key or "").strip()
    if not url_base or not key:
        return False, [], "Configura URL y Publishable Key de Supabase."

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
    url_base = str(url_base or "").strip().rstrip("/")
    key = str(key or "").strip()
    nombre = str(nombre or "").strip()
    if not url_base or not key:
        return False, None, "Configura URL y Publishable Key de Supabase."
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
        return False, None, _extraer_error_http(e)
    except Exception as e:
        return False, None, str(e)


def _invocar_edge_provision(url_base, key, payload):
    """Invoca la Edge Function `ronda-provision` con el JWT del usuario Creador."""
    url_base = str(url_base or "").strip().rstrip("/")
    key = str(key or "").strip()
    if not url_base or not key:
        return False, None, "Configura URL y Publishable Key de Supabase."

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
                "Falta desplegar la Edge Function 'ronda-provision' en Supabase Dashboard → Edge Functions (supabase/functions/ronda-provision/index.ts).",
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
