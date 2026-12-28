"""
Servicio comercial de licencias offline firmadas (HMAC), activación de locales,
credenciales recordadas y seguridad del Panel Maestro del Creador para Ronda.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import urllib.parse
import uuid
from datetime import date, timedelta

import database

# Clave interna de firma HMAC para códigos de activación offline (Ronda v1)
_HMAC_SECRET = b"Ronda::CommercialLicense::CO::v1::9f4e2a7c1d8b"
_REMEMBER_XOR = b"RondaDesktopRememberStore2026"

VENDOR_WHATSAPP_DEFAULT = "573005390069"
DEFAULT_MASTER_PIN = "2026"

META_LOCAL_ID = "local.id"
META_LICENSE_STATUS = "local.license_status"
META_LICENSE_PLAN = "local.license_plan"
META_LICENSE_EXPIRES = "local.license_expires_at"
META_LICENSE_CODE = "local.activation_code"
META_MASTER_PIN_HASH = "creator.master_pin_hash"
META_VENDOR_WHATSAPP = "creator.vendor_whatsapp"

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

PLANES_LICENCIA = {
    "Prueba": ("PRB", 7),
    "Mensual": ("MEN", 30),
    "Trimestral": ("TRI", 90),
    "Anual": ("ANU", 365),
    "Vitalicia": ("VIT", None),
}

CODE_TO_PLAN = {code: name for name, (code, _days) in PLANES_LICENCIA.items()}
ESTADOS_LICENCIA = ["ACTIVA", "PRUEBA", "SUSPENDIDA", "VENCIDA"]


# ==========================================
# WHATSAPP COMERCIAL Y SOPORTE DEL CREADOR
# ==========================================

def obtener_whatsapp_vendedor():
    """Devuelve solo los dígitos del WhatsApp comercial (ej. 573005390069)."""
    raw = database.obtener_meta(META_VENDOR_WHATSAPP, VENDOR_WHATSAPP_DEFAULT).strip()
    digits = "".join(ch for ch in raw if ch.isdigit())
    if not digits:
        return VENDOR_WHATSAPP_DEFAULT
    if len(digits) == 10 and digits.startswith("3"):
        return "57" + digits
    return digits


def formatear_whatsapp_vendedor():
    digits = obtener_whatsapp_vendedor()
    if digits.startswith("57") and len(digits) == 12:
        return f"+57 {digits[2:5]} {digits[5:8]} {digits[8:]}"
    return f"+{digits}"


def guardar_whatsapp_vendedor(telefono):
    digits = "".join(ch for ch in (telefono or "") if ch.isdigit())
    if len(digits) == 10 and digits.startswith("3"):
        digits = "57" + digits
    if digits:
        database.guardar_meta(META_VENDOR_WHATSAPP, digits)


def build_vendor_access_request_url():
    msg = (
        "Hola, estoy interesado en adquirir Ronda para mi estanco o resto-bar. "
        "¿Me puedes brindar información y activar acceso?"
    )
    return f"https://wa.me/{obtener_whatsapp_vendedor()}?text={urllib.parse.quote(msg)}"


def build_vendor_password_support_url(username=""):
    clean_user = (username or "").strip()
    if clean_user:
        msg = (
            f"Hola, soy administrador de un local en Ronda (usuario: {clean_user}) "
            "y necesito apoyo para restablecer mi contraseña."
        )
    else:
        msg = (
            "Hola, soy administrador de un local en Ronda "
            "y necesito apoyo para restablecer mi contraseña."
        )
    return f"https://wa.me/{obtener_whatsapp_vendedor()}?text={urllib.parse.quote(msg)}"


def build_activation_code_whatsapp_url(codigo, plan, fecha_vence="", nombre_local=""):
    vence_txt = f" (vigente hasta {fecha_vence})" if fecha_vence else " (sin vencimiento)"
    local_txt = f" para *{nombre_local}*" if nombre_local else ""
    msg = (
        f"¡Hola! Aquí tienes tu código de activación de *Ronda*{local_txt}:\n\n"
        f"🔑 Código: *{codigo}*\n"
        f"📋 Plan: {plan}{vence_txt}\n\n"
        "Abre Ronda, toca *Activar con código* y pégalo para empezar a vender."
    )
    return f"https://wa.me/?text={urllib.parse.quote(msg)}"


# ==========================================
# PIN MAESTRO DEL CREADOR
# ==========================================

def _hash_pin(pin):
    return hashlib.sha256(f"RONDA_MASTER_PIN::{pin.strip()}".encode("utf-8")).hexdigest()


def verificar_pin_maestro(pin):
    if not pin or not pin.strip():
        return False
    stored = database.obtener_meta(META_MASTER_PIN_HASH, "")
    expected = stored if stored else _hash_pin(DEFAULT_MASTER_PIN)
    return hmac.compare_digest(_hash_pin(pin), expected)


def cambiar_pin_maestro(nuevo_pin):
    clean = (nuevo_pin or "").strip()
    if len(clean) < 4:
        return False, "El PIN Maestro debe tener al menos 4 caracteres."
    database.guardar_meta(META_MASTER_PIN_HASH, _hash_pin(clean))
    return True, "PIN Maestro actualizado correctamente."


# ==========================================
# CÓDIGOS DE ACTIVACIÓN FIRMADOS (OFFLINE)
# ==========================================

def _firmar_payload(plan_code, exp_token, nonce):
    payload = f"RONDA|v1|{plan_code}|{exp_token}|{nonce}".encode("utf-8")
    return hmac.new(_HMAC_SECRET, payload, hashlib.sha256).hexdigest()[:8].upper()


def generar_codigo_activacion(plan="Anual", fecha_vence=None):
    """
    Genera un código de activación firmado offline.
    Formato: RND-<PLAN3>-<YYYYMMDD|PERM>-<NONCE4>-<SIG8>
    """
    plan_code, dias_default = PLANES_LICENCIA.get(plan, ("ANU", 365))

    if plan == "Vitalicia" and not fecha_vence:
        exp_token = "PERM"
        vence_iso = ""
    elif fecha_vence:
        limpio = str(fecha_vence).strip().replace("-", "")
        if len(limpio) != 8 or not limpio.isdigit():
            raise ValueError("La fecha de vencimiento debe tener formato YYYY-MM-DD.")
        exp_token = limpio
        vence_iso = f"{limpio[:4]}-{limpio[4:6]}-{limpio[6:8]}"
    else:
        vence_date = date.today() + timedelta(days=dias_default or 30)
        exp_token = vence_date.strftime("%Y%m%d")
        vence_iso = vence_date.isoformat()

    nonce = "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
    sig = _firmar_payload(plan_code, exp_token, nonce)
    codigo = f"RND-{plan_code}-{exp_token}-{nonce}-{sig}"
    return codigo, vence_iso


def validar_codigo_activacion(codigo):
    """
    Valida formato, firma criptográfica HMAC y vigencia de un código de activación.
    Retorna (True, info_dict) o (False, mensaje_error).
    """
    clean = (codigo or "").strip().upper().replace(" ", "")
    partes = clean.split("-")
    if len(partes) != 5 or partes[0] != "RND":
        return False, "Formato inválido. Debe verse como RND-ANU-20271228-XXXX-XXXXXXXX."

    _, plan_code, exp_token, nonce, sig = partes
    if plan_code not in CODE_TO_PLAN:
        return False, "El código contiene un plan no reconocido."

    if len(nonce) != 4 or len(sig) != 8:
        return False, "El código está incompleto o alterado."

    expected_sig = _firmar_payload(plan_code, exp_token, nonce)
    if not hmac.compare_digest(sig, expected_sig):
        return False, "Código de activación inválido (firma no coincide)."

    vence_iso = ""
    if exp_token != "PERM":
        if len(exp_token) != 8 or not exp_token.isdigit():
            return False, "La fecha del código es inválida."
        try:
            vence_date = date(int(exp_token[:4]), int(exp_token[4:6]), int(exp_token[6:8]))
        except ValueError:
            return False, "La fecha del código es inválida."
        if vence_date < date.today():
            return False, f"Este código expiró el {vence_date.isoformat()}. Solicita uno nuevo."
        vence_iso = vence_date.isoformat()

    plan_nombre = CODE_TO_PLAN[plan_code]
    estado = "PRUEBA" if plan_nombre == "Prueba" else "ACTIVA"
    return True, {
        "codigo": clean,
        "plan": plan_nombre,
        "plan_code": plan_code,
        "vence": vence_iso,
        "estado": estado,
    }


# ==========================================
# ESTADO DE LICENCIA DEL LOCAL
# ==========================================

def obtener_o_crear_local_id():
    local_id = database.obtener_meta(META_LOCAL_ID, "")
    if not local_id:
        local_id = f"RND-{uuid.uuid4().hex[:8].upper()}"
        database.guardar_meta(META_LOCAL_ID, local_id)
    return local_id


def obtener_estado_licencia():
    """Evalúa el estado comercial del equipo actual (offline-first)."""
    local_id = obtener_o_crear_local_id()
    status = database.obtener_meta(META_LICENSE_STATUS, "").strip().upper()
    plan = database.obtener_meta(META_LICENSE_PLAN, "").strip()
    vence = database.obtener_meta(META_LICENSE_EXPIRES, "").strip()
    codigo = database.obtener_meta(META_LICENSE_CODE, "").strip()

    cfg = database.obtener_configuracion()
    cant_usuarios = database.obtener_cantidad_usuarios()

    # Compatibilidad automática con instalaciones anteriores ya configuradas (v1.2.x)
    if not status:
        if cfg and cant_usuarios > 0:
            database.guardar_meta(META_LICENSE_STATUS, "ACTIVA")
            database.guardar_meta(META_LICENSE_PLAN, "Local")
            status = "ACTIVA"
            plan = "Local"
        else:
            return {
                "estado": "SIN_ACTIVAR",
                "permitido": False,
                "plan": "",
                "vence": "",
                "dias_restantes": None,
                "codigo": "",
                "local_id": local_id,
                "mensaje": "Este equipo aún no ha sido activado. Solicita acceso o ingresa tu código.",
            }

    if status == "SUSPENDIDA":
        return {
            "estado": "SUSPENDIDA",
            "permitido": False,
            "plan": plan or "Comercial",
            "vence": vence,
            "dias_restantes": 0,
            "codigo": codigo,
            "local_id": local_id,
            "mensaje": f"Licencia suspendida. Comunícate por WhatsApp al {formatear_whatsapp_vendedor()}.",
        }

    dias_restantes = None
    if vence:
        try:
            vence_date = date.fromisoformat(vence)
            dias_restantes = (vence_date - date.today()).days
            if dias_restantes < 0:
                status = "VENCIDA"
        except ValueError:
            pass

    if status == "VENCIDA":
        return {
            "estado": "VENCIDA",
            "permitido": False,
            "plan": plan or "Comercial",
            "vence": vence,
            "dias_restantes": 0,
            "codigo": codigo,
            "local_id": local_id,
            "mensaje": (
                f"Tu licencia venció el {vence}. "
                "Ingresa un código de renovación o escríbenos por WhatsApp."
                if vence
                else "Tu licencia está vencida. Ingresa un código de renovación."
            ),
        }

    if cant_usuarios == 0 or not cfg:
        return {
            "estado": status,
            "permitido": False,
            "plan": plan or "Comercial",
            "vence": vence,
            "dias_restantes": dias_restantes,
            "codigo": codigo,
            "local_id": local_id,
            "mensaje": "Falta completar la creación del local o del usuario Administrador.",
        }

    aviso = ""
    if dias_restantes is not None and dias_restantes <= 5:
        aviso = f"Licencia vigente ({dias_restantes} día(s) restantes)."

    return {
        "estado": status,
        "permitido": True,
        "plan": plan or "Comercial",
        "vence": vence,
        "dias_restantes": dias_restantes,
        "codigo": codigo,
        "local_id": local_id,
        "mensaje": aviso,
    }


def guardar_licencia_manual(estado, plan, fecha_vence="", codigo=""):
    obtener_o_crear_local_id()
    database.guardar_meta(META_LICENSE_STATUS, (estado or "ACTIVA").strip().upper())
    database.guardar_meta(META_LICENSE_PLAN, (plan or "Anual").strip())
    database.guardar_meta(META_LICENSE_EXPIRES, (fecha_vence or "").strip())
    if codigo:
        database.guardar_meta(META_LICENSE_CODE, codigo.strip().upper())


def activar_local_con_codigo(
    codigo,
    nombre_local="",
    tipo_negocio="Estanco / Resto-bar",
    whatsapp_dueno="",
    admin_usuario="",
    admin_clave="",
    cargar_catalogo=True,
):
    """
    Aplica un código de activación firmado (sirve tanto para primera activación
    como para renovar un local ya existente).
    """
    ok, info = validar_codigo_activacion(codigo)
    if not ok:
        return False, info

    cfg_actual = database.obtener_configuracion()
    cant_usuarios = database.obtener_cantidad_usuarios()

    # Si es primera activación, exigir nombre del local y usuario admin
    if not cfg_actual:
        if not (nombre_local or "").strip():
            return False, "Ingresa el nombre de tu estanco o resto-bar."
        propina = 0.0 if "Licorera" in tipo_negocio else 10.0
        database.guardar_configuracion(
            nombre_empresa=nombre_local.strip(),
            propietario="",
            telefono="",
            direccion="",
            mensaje_ticket="¡Gracias por su visita!",
            impresora_ticket="",
            pais_operacion="Colombia",
            supabase_url="",
            supabase_key="",
            tema="Light",
            whatsapp_dueno=(whatsapp_dueno or "").strip(),
            propina_porcentaje=propina,
            tipo_negocio=tipo_negocio or "Estanco / Resto-bar",
        )
        if cargar_catalogo:
            database.cargar_plantilla_estanco_bar()

    if cant_usuarios == 0:
        u = (admin_usuario or "").strip()
        p = (admin_clave or "").strip()
        if not u or len(p) < 4:
            return False, "Crea un usuario Administrador y una contraseña de al menos 4 caracteres."
        if not database.crear_usuario(u, p, "Administrador", nombre=u):
            return False, "No se pudo crear el usuario Administrador."

    guardar_licencia_manual(
        estado=info["estado"],
        plan=info["plan"],
        fecha_vence=info["vence"],
        codigo=info["codigo"],
    )
    vence_txt = f" (vigente hasta {info['vence']})" if info["vence"] else " (sin vencimiento)"
    return True, f"Licencia {info['plan']} activada correctamente{vence_txt}."


# ==========================================
# RECORDAR CREDENCIALES (POR EQUIPO)
# ==========================================

def _ruta_remember_file():
    base_dir = os.path.dirname(os.path.abspath(database.DB_NAME))
    return os.path.join(base_dir, "remembered_login.json")


def _xor_bytes(data_bytes):
    key = _REMEMBER_XOR
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(data_bytes))


def guardar_credenciales_recordadas(usuario, clave):
    try:
        payload = {
            "u": (usuario or "").strip(),
            "p": base64.b64encode(_xor_bytes((clave or "").encode("utf-8"))).decode("ascii"),
        }
        with open(_ruta_remember_file(), "w", encoding="utf-8") as f:
            json.dump(payload, f)
    except Exception:
        pass


def cargar_credenciales_recordadas():
    ruta = _ruta_remember_file()
    if not os.path.exists(ruta):
        return None
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            data = json.load(f)
        u = data.get("u", "")
        raw_p = base64.b64decode(data.get("p", "").encode("ascii"))
        p = _xor_bytes(raw_p).decode("utf-8")
        if u:
            return {"usuario": u, "clave": p}
    except Exception:
        pass
    return None


def limpiar_credenciales_recordadas():
    try:
        ruta = _ruta_remember_file()
        if os.path.exists(ruta):
            os.remove(ruta)
    except Exception:
        pass
