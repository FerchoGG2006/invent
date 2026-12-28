"""
Identidad visual y utilidades de recursos para Ronda.
Soporta ejecución en desarrollo y empaquetado con PyInstaller (_MEIPASS).
"""
import os
import sys

APP_NAME = "Ronda"
APP_TAGLINE = "Estancos & Resto-bares"
BRAND_DARK = "#0F1115"
BRAND_GOLD = "#F59E0B"
BRAND_GOLD_LIGHT = "#FBBF24"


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
    """Carga el logo oficial de Ronda como CTkImage para Splash, Login y Header."""
    try:
        png_path = obtener_ruta_asset("logo.png")
        if not os.path.exists(png_path):
            return None
        from PIL import Image
        import customtkinter as ctk
        pil_img = Image.open(png_path).convert("RGBA")
        return ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=tamano)
    except Exception:
        return None
