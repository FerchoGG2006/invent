"""
Sistema de diseño centralizado de Ronda respaldado directamente por assets/tokens.json.
Garantiza contraste WCAG 2.1 (>= 4.5:1 en texto normal y >= 3:1 en controles esenciales)
tanto en tema Claro (día) como en tema Oscuro (modo noche).
"""
import json
import os
import sys

# Respaldo embebido idéntico a assets/tokens.json (por seguridad en entornos sin archivo)
_FALLBACK_TOKENS = {
    "version": "1.0",
    "brand": {
        "coal": "#101114",
        "gold": "#FFAD00",
        "sun": "#FFCA33",
        "amber": "#EE9400",
        "onGold": "#101114",
        "onCoal": "#FFFFFF",
    },
    "themes": {
        "light": {
            "canvas": "#F6F5F2",
            "surface": "#FFFFFF",
            "soft": "#EFEFEB",
            "ink": "#151619",
            "muted": "#535863",
            "line": "#DBDCDF",
            "edge": "#84858C",
            "selected": "#FFF2CC",
            "focus": "#844500",
            "success": "#11683D",
            "warning": "#8A4800",
            "danger": "#B4232B",
            "info": "#2459A2",
        },
        "dark": {
            "canvas": "#121316",
            "surface": "#1D1F24",
            "soft": "#292C32",
            "ink": "#F8F8F9",
            "muted": "#BCC1CA",
            "line": "#393D45",
            "edge": "#868D99",
            "selected": "#443417",
            "focus": "#FFC64A",
            "success": "#6AE3A3",
            "warning": "#FFCA65",
            "danger": "#FF9095",
            "info": "#91C4FF",
        },
    },
    "font": ["Inter", "Segoe UI", "Arial", "sans-serif"],
    "space": [4, 8, 12, 16, 20, 24, 32, 48],
    "radius": {"control": 10, "panel": 16, "pill": 999},
    "height": {"button": 44, "touch": 48, "checkout": 60},
    "type": {"label": 13, "body": 16, "price": 20, "panel": 24, "title": 32, "total": 36},
    "motion": {"press": 100, "hover": 150, "enter": 200, "add": 240},
    "easing": "cubic-bezier(.2,0,0,1)",
}


def _cargar_tokens():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ruta = os.path.join(base, "assets", "tokens.json")
    try:
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if "brand" in data and "themes" in data:
                return data
    except Exception:
        pass
    return _FALLBACK_TOKENS


TOKENS = _cargar_tokens()
_B = TOKENS["brand"]
_L = TOKENS["themes"]["light"]
_D = TOKENS["themes"]["dark"]

# --- Identidad de marca (Carbón + Sol/Oro/Ámbar) ---
COAL = _B["coal"]           # #101114
GOLD = _B["gold"]           # #FFAD00
SUN = _B["sun"]             # #FFCA33
AMBER = _B["amber"]         # #EE9400
ON_GOLD = _B["onGold"]      # #101114
ON_COAL = _B["onCoal"]      # #FFFFFF

# --- Barra lateral Carbón ---
SIDEBAR_BG = COAL
SIDEBAR_HOVER = "#1C1E24"
SIDEBAR_DIVIDER = "#252830"
SIDEBAR_TEXT = ON_COAL
SIDEBAR_MUTED = "#BCC1CA"
SIDEBAR_ACTIVE_BG = GOLD
SIDEBAR_ACTIVE_HOVER = AMBER
SIDEBAR_ACTIVE_TEXT = ON_GOLD
SIDEBAR_FOCUS = SUN

# --- Superficies neutras (Light / Dark de tokens.json) ---
CANVAS_BG = (_L["canvas"], _D["canvas"])            # #F6F5F2 / #121316
SURFACE_BG = (_L["surface"], _D["surface"])         # #FFFFFF / #1D1F24
SURFACE_SUBTLE = (_L["soft"], _D["soft"])           # #EFEFEB / #292C32
BORDER_SUBTLE = (_L["line"], _D["line"])            # #DBDCDF / #393D45
BORDER_STRONG = (_L["edge"], _D["edge"])            # #84858C / #868D99
FOCUS_RING = (_L["focus"], _D["focus"])             # #844500 / #FFC64A

# --- Tipografía ---
TEXT_PRIMARY = (_L["ink"], _D["ink"])               # #151619 / #F8F8F9
TEXT_SECONDARY = (_L["muted"], _D["muted"])         # #535863 / #BCC1CA
TEXT_MUTED = (_L["muted"], _D["muted"])             # #535863 / #BCC1CA

# --- CTA Principal único de marca (Oro -> Ámbar con texto Carbón onGold) ---
PRIMARY_BG = GOLD
PRIMARY_HOVER = AMBER
PRIMARY_SUN = SUN
PRIMARY_TEXT = ON_GOLD

# --- Selección activa / Píldora destacada (Carbón en claro, Oro en oscuro) ---
ACTIVE_BG = (COAL, GOLD)
ACTIVE_HOVER = ("#25272E", AMBER)
ACTIVE_TEXT = (ON_COAL, ON_GOLD)

# --- Acento suave dorado (ítem agregado, método de pago activo, combos, mesas ocupadas) ---
SELECTED_BG = (_L["selected"], _D["selected"])      # #FFF2CC / #443417
ACCENT_SOFT_BG = SELECTED_BG
ACCENT_SOFT_HOVER = ("#FFE7A3", "#56421D")
ACCENT_SOFT_BORDER = (AMBER, GOLD)
ACCENT_SOFT_TEXT = (_L["warning"], _D["warning"])   # #8A4800 / #FFCA65

HIGHLIGHT_BG = SELECTED_BG
HIGHLIGHT_BORDER = (GOLD, GOLD)
PAY_ACTIVE_BG = SELECTED_BG
PAY_ACTIVE_BORDER = (AMBER, GOLD)
PAY_ACTIVE_TEXT = (_L["ink"], _D["ink"])

# --- Botones neutros / secundarios ---
NEUTRAL_BG = (_L["soft"], _D["soft"])
NEUTRAL_HOVER = ("#E3E3DE", "#353941")
NEUTRAL_BORDER = (_L["edge"], _D["edge"])
NEUTRAL_TEXT = (_L["ink"], _D["ink"])

BADGE_KEY_BG = (_L["soft"], _D["soft"])
BADGE_KEY_TEXT = (_L["ink"], _D["ink"])

# --- Semánticos WCAG >= 4.5:1 ---
SUCCESS_TEXT = (_L["success"], _D["success"])       # #11683D / #6AE3A3
SUCCESS_SOFT_BG = ("#E7F6EE", "#163125")
SUCCESS_SOFT_BORDER = ("#9CD5B8", "#2B6A4E")

WARNING_TEXT = (_L["warning"], _D["warning"])       # #8A4800 / #FFCA65
WARNING_SOFT_BG = SELECTED_BG
WARNING_SOFT_BORDER = (AMBER, GOLD)

DANGER_TEXT = (_L["danger"], _D["danger"])          # #B4232B / #FF9095
DANGER_SOFT_BG = ("#FCEBEC", "#3A1C20")
DANGER_SOFT_HOVER = ("#F8D7D9", "#4E242A")
DANGER_SOFT_BORDER = ("#E6A3A7", "#8B363C")
DANGER_SOLID_BG = _L["danger"]
DANGER_SOLID_HOVER = "#8F1B22"

INFO_TEXT = (_L["info"], _D["info"])                # #2459A2 / #91C4FF
INFO_SOFT_BG = ("#EAF1FB", "#1A2B42")
INFO_SOFT_BORDER = ("#A8C4EA", "#335682")

TOAST_BG = (COAL, "#292C32")
TOAST_BORDER = (_L["success"], _D["success"])

# --- Escala espacial, radios, alturas y tiempos de tokens.json ---
SPACE = tuple(TOKENS.get("space", [4, 8, 12, 16, 20, 24, 32, 48]))
RADIUS_CONTROL = int(TOKENS["radius"]["control"])   # 10
RADIUS_PANEL = int(TOKENS["radius"]["panel"])       # 16
RADIUS_PILL = 18

HEIGHT_BUTTON = int(TOKENS["height"]["button"])     # 44
HEIGHT_TOUCH = int(TOKENS["height"]["touch"])       # 48
HEIGHT_CHECKOUT = int(TOKENS["height"]["checkout"]) # 60

MOTION_PRESS = int(TOKENS["motion"]["press"])       # 100 ms
MOTION_HOVER = int(TOKENS["motion"]["hover"])       # 150 ms
MOTION_ENTER = int(TOKENS["motion"]["enter"])       # 200 ms
MOTION_ADD = int(TOKENS["motion"]["add"])           # 240 ms

# --- Tipografía adaptativa (Inter si está instalada, si no Segoe UI) ---
_FONT_FAMILY_CACHE = None


def get_font_family():
    """Selecciona Inter si está instalada en el sistema; de lo contrario Segoe UI o Arial."""
    global _FONT_FAMILY_CACHE
    if _FONT_FAMILY_CACHE:
        return _FONT_FAMILY_CACHE
    try:
        import tkinter.font as tkfont
        disponibles = {f.lower(): f for f in tkfont.families()}
        for cand in TOKENS.get("font", ["Inter", "Segoe UI", "Arial"]):
            key = cand.strip().strip('"').lower()
            if key in disponibles:
                _FONT_FAMILY_CACHE = disponibles[key]
                return _FONT_FAMILY_CACHE
    except Exception:
        pass
    _FONT_FAMILY_CACHE = "Segoe UI"
    return _FONT_FAMILY_CACHE


_CTK_FONT_CACHE = {}


def font(size=12, weight="normal"):
    """Devuelve tupla de fuente consistente con la familia activa."""
    fam = get_font_family()
    return (fam, size, weight) if weight and weight != "normal" else (fam, size)


def ctk_font(size=12, weight="normal"):
    """Devuelve una instancia compartida de CTkFont (con escala DPI exacta) para labels nativos rápidos."""
    key = (int(size), weight or "normal")
    cached = _CTK_FONT_CACHE.get(key)
    if cached is not None:
        return cached
    fam = get_font_family()
    try:
        import customtkinter as ctk
        w = "bold" if weight == "bold" else "normal"
        slant = "italic" if weight == "italic" else "roman"
        f_obj = ctk.CTkFont(family=fam, size=int(size), weight=w, slant=slant)
        _CTK_FONT_CACHE[key] = f_obj
        return f_obj
    except Exception:
        return (fam, -abs(int(size)), weight) if weight and weight != "normal" else (fam, -abs(int(size)))


def is_dark():
    try:
        import customtkinter as ctk
        return ctk.get_appearance_mode() == "Dark"
    except Exception:
        return False


def resolve(color_val):
    """Resuelve una tupla (light, dark) al hex del tema actual (para ttk, Tk nativo y Matplotlib)."""
    if isinstance(color_val, (tuple, list)) and len(color_val) >= 2:
        return color_val[1] if is_dark() else color_val[0]
    return color_val


def fmt_cop(valor):
    """Formatea pesos colombianos con separador de miles por punto (ej. $25.500)."""
    try:
        num = float(valor)
        if num < 0:
            return f"-${abs(num):,.0f}".replace(",", ".")
        return f"${num:,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return "$0"


def _luminance(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_ratio(hex1, hex2):
    """Calcula la relación de contraste WCAG 2.1 entre dos colores hexadecimales."""
    l1, l2 = _luminance(hex1), _luminance(hex2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)
