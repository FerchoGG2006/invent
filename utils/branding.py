"""
Identidad visual y utilidades de recursos para Ronda.
Soporta ejecución en desarrollo y empaquetado con PyInstaller (_MEIPASS).
"""
import os
import re
import sys
import unicodedata

APP_NAME = "Ronda"
APP_TAGLINE = "Estancos & Resto-bares"
BRAND_DARK = "#111318"
BRAND_GOLD = "#F59E0B"
BRAND_GOLD_LIGHT = "#FBBF24"

_ICON_CACHE = {}
_PRODUCT_IMG_CACHE = {}


def obtener_ruta_asset(nombre_archivo):
    """Devuelve la ruta absoluta de un recurso en assets/, compatible con PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", nombre_archivo)


def aplicar_icono_ventana(ventana):
    """Aplica el ícono oficial de Ronda a cualquier ventana Tk / CTkToplevel."""
    try:
        ico_path = obtener_ruta_asset("logo.ico")
        if os.path.exists(ico_path) and sys.platform.startswith("win"):
            ventana.iconbitmap(ico_path)
            return
        png_path = obtener_ruta_asset("logo.png")
        if os.path.exists(png_path):
            from PIL import Image, ImageTk
            img = ImageTk.PhotoImage(Image.open(png_path).resize((64, 64), Image.Resampling.LANCZOS))
            ventana.iconphoto(True, img)
            ventana._ronda_icon_ref = img
    except Exception:
        pass


def cargar_logo_ctk(tamano=(72, 72)):
    """Carga el logo oficial de Ronda como CTkImage para Splash, Login y Barra Lateral."""
    key = ("logo", tamano)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    try:
        png_path = obtener_ruta_asset("logo.png")
        if not os.path.exists(png_path):
            return None
        from PIL import Image
        import customtkinter as ctk
        pil_img = Image.open(png_path).convert("RGBA")
        ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=tamano)
        _ICON_CACHE[key] = ctk_img
        return ctk_img
    except Exception:
        return None


def cargar_icono_ctk(nombre, variante="auto", tamano=(18, 18)):
    """Carga un ícono monocromático nítido desde assets/icons/ con caché.
    variante:
      - 'auto': oscuro en modo claro, claro en modo oscuro
      - 'light': siempre claro (#E2E8F0, ideal sobre barra obsidiana)
      - 'dark': siempre oscuro (#111318, ideal sobre píldora dorada)
      - 'muted': gris neutro (#64748B)
      - 'solid': archivo exacto '<nombre>.png' (ej. 'star_gold', 'check_green')
    """
    key = (nombre, variante, tamano)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    try:
        from PIL import Image
        import customtkinter as ctk

        if variante == "solid":
            p = obtener_ruta_asset(os.path.join("icons", f"{nombre}.png"))
            if not os.path.exists(p):
                return None
            pil = Image.open(p).convert("RGBA")
            ctk_img = ctk.CTkImage(light_image=pil, dark_image=pil, size=tamano)
        elif variante == "auto":
            p_dark = obtener_ruta_asset(os.path.join("icons", f"{nombre}_dark.png"))
            p_light = obtener_ruta_asset(os.path.join("icons", f"{nombre}_light.png"))
            if not (os.path.exists(p_dark) and os.path.exists(p_light)):
                return None
            pil_l = Image.open(p_dark).convert("RGBA")
            pil_d = Image.open(p_light).convert("RGBA")
            ctk_img = ctk.CTkImage(light_image=pil_l, dark_image=pil_d, size=tamano)
        else:
            p = obtener_ruta_asset(os.path.join("icons", f"{nombre}_{variante}.png"))
            if not os.path.exists(p):
                return None
            pil = Image.open(p).convert("RGBA")
            ctk_img = ctk.CTkImage(light_image=pil, dark_image=pil, size=tamano)

        _ICON_CACHE[key] = ctk_img
        return ctk_img
    except Exception:
        return None


def _normalizar_texto(texto):
    if not texto:
        return ""
    s = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")
    return s.lower().strip()


def resolver_imagen_producto(imagen_ruta, nombre="", categoria="", es_combo=0):
    """Devuelve la ruta de imagen real del producto o la ilustración limpia más acorde en assets/products/."""
    if imagen_ruta and os.path.exists(imagen_ruta):
        return imagen_ruta

    nom = _normalizar_texto(nombre)
    cat = _normalizar_texto(categoria)

    if es_combo or any(k in nom for k in ("combo", "cubeta", "sixpack", "promocion")):
        clave = "combo"
    elif "hielo" in nom:
        clave = "hielo"
    elif any(k in nom for k in ("amarillo", "manzanares")):
        clave = "aguardiente_amarillo"
    elif any(k in nom for k in ("aguardiente", "antioqu", "nectar", "cristal 750", "ron ", "caldas", "medellin")):
        clave = "aguardiente"
    elif any(k in nom for k in ("whisky", "whiskey", "buchanan", "old parr", "chivas", "black label", "red label", "tequila", "vodka", "ginebra", "jager")):
        clave = "whisky"
    elif any(k in nom for k in ("breta", "soda", "tonic", "ginger")):
        clave = "soda"
    elif any(k in nom for k in ("agua", "brisa", "manantial", "cristal")):
        clave = "agua"
    elif any(k in nom for k in ("coca", "pepsi", "gaseosa", "colombiana", "postob", "manzana", "sprite", "quatro", "red bull", "monster", "energiz", "speed", "vive 100", "electrolit", "gatorade")):
        clave = "gaseosa"
    elif any(k in nom for k in ("cerveza", "aguila", "poker", "club colombia", "corona", "heineken", "stella", "bbc", "costena", "budweiser", "michelob", "redd")):
        clave = "cerveza"
    elif any(k in nom for k in ("alitas", "picada", "hamburguesa", "papas", "patac", "chicharr", "perro", "empanada", "arepa", "nachos", "mani", "mecato", "plato", "comida")):
        clave = "comida"
    elif any(k in nom for k in ("michelada", "mojito", "coctel", "shot", "margarita", "gin ", "trago", "smirnoff")):
        clave = "coctel"
    elif any(k in nom for k in ("cigarrillo", "marlboro", "lucky", "mustang", "vape", "cajetilla")):
        clave = "cigarrillos"
    elif "cervez" in cat:
        clave = "cerveza"
    elif "aguardiente" in cat or "ron" in cat:
        clave = "aguardiente"
    elif "whisky" in cat or "licor" in cat:
        clave = "whisky"
    elif "coctel" in cat or "trago" in cat:
        clave = "coctel"
    elif "bebida" in cat:
        clave = "agua"
    elif "comida" in cat or "picada" in cat:
        clave = "comida"
    elif "combo" in cat:
        clave = "combo"
    elif "mecato" in cat or "cigarr" in cat:
        clave = "cigarrillos"
    else:
        clave = "generico"

    ruta = obtener_ruta_asset(os.path.join("products", f"{clave}.png"))
    if os.path.exists(ruta):
        return ruta
    return obtener_ruta_asset(os.path.join("products", "generico.png"))


def cargar_imagen_producto_ctk(imagen_ruta, nombre="", categoria="", es_combo=0, tamano=(54, 68)):
    """Carga y escala proporcionalmente (sin deformar) la foto o ilustración de un producto como CTkImage en caché."""
    ruta = resolver_imagen_producto(imagen_ruta, nombre, categoria, es_combo)
    if not ruta or not os.path.exists(ruta):
        return None
    key = (ruta, tamano)
    if key in _PRODUCT_IMG_CACHE:
        return _PRODUCT_IMG_CACHE[key]
    try:
        from PIL import Image, ImageOps
        import customtkinter as ctk

        src = Image.open(ruta).convert("RGBA")
        # Ajustar proporcionalmente sobre lienzo transparente de tamaño HiDPI (2x)
        tw, th = tamano[0] * 2, tamano[1] * 2
        fitted = ImageOps.contain(src, (tw, th), method=Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        ox = (tw - fitted.width) // 2
        oy = (th - fitted.height) // 2
        canvas.alpha_composite(fitted, (ox, oy))

        ctk_img = ctk.CTkImage(light_image=canvas, dark_image=canvas, size=tamano)
        _PRODUCT_IMG_CACHE[key] = ctk_img
        return ctk_img
    except Exception:
        return None


_VOL_RE = re.compile(r"\s+(\d+(?:[.,]\d+)?)\s*(ml|l|lt|oz|g|gr|kg)\b", re.IGNORECASE)


def separar_nombre_presentacion(nombre, unidad_medida="", es_combo=0):
    """Separa el nombre limpio y una línea breve de presentación (ej. 'Club Colombia Dorada', '330 ml')."""
    txt = (nombre or "").strip()
    unidad = (unidad_medida or "").strip()
    if es_combo:
        return txt, "Combo"

    m = _VOL_RE.search(txt)
    if m:
        num = m.group(1).replace(",", ".")
        suf = m.group(2).lower()
        suf_fmt = "L" if suf in ("l", "lt") else suf
        presentacion = f"{num} {suf_fmt}"
        limpio = (txt[:m.start()] + txt[m.end():]).strip(" -/")
        limpio = re.sub(r"\s{2,}", " ", limpio)
        return limpio or txt, presentacion

    if unidad and unidad.lower() not in ("unidad", "und", "u", ""):
        return txt, unidad
    return txt, "—"

