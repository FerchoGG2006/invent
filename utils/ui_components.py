"""
Biblioteca de componentes compartidos de Ronda construidos sobre utils/theme.py (tokens.json).
Centraliza paneles, encabezados, botones, campos con foco visible, badges de estado,
tooltips accesibles (teclado y puntero), diálogos con retorno de foco y estilos de tablas.
"""
import tkinter as tk
from tkinter import ttk
import customtkinter as ctk
from utils import theme as T
from utils.branding import aplicar_icono_ventana


def aplicar_focus_ring(widget, border_normal=None):
    """Resalta el borde de campos/controles al recibir foco de teclado según token focus."""
    normal = border_normal or T.BORDER_STRONG

    def _on_in(_e):
        try:
            widget.configure(border_color=T.FOCUS_RING, border_width=2)
        except Exception:
            pass

    def _on_out(_e):
        try:
            widget.configure(border_color=normal, border_width=1)
        except Exception:
            pass

    widget.bind("<FocusIn>", _on_in, add="+")
    widget.bind("<FocusOut>", _on_out, add="+")
    return widget


def RondaPanel(master, **kwargs):
    """Tarjeta / panel elevado sobre surface con borde line y radio de 16 px."""
    defaults = {
        "fg_color": T.SURFACE_BG,
        "border_color": T.BORDER_SUBTLE,
        "border_width": 1,
        "corner_radius": T.RADIUS_PANEL,
    }
    defaults.update(kwargs)
    return ctk.CTkFrame(master, **defaults)


def RondaButton(master, text="", variant="secondary", height=None, **kwargs):
    """Botón estandarizado de Ronda con variantes primary, checkout, secondary, soft, active y danger."""
    if variant == "checkout":
        style = {
            "fg_color": T.PRIMARY_BG,
            "hover_color": T.PRIMARY_HOVER,
            "text_color": T.PRIMARY_TEXT,
            "border_width": 0,
            "height": height or T.HEIGHT_CHECKOUT,
            "corner_radius": 14,
            "font": T.font(15, "bold"),
        }
    elif variant == "primary":
        style = {
            "fg_color": T.PRIMARY_BG,
            "hover_color": T.PRIMARY_HOVER,
            "text_color": T.PRIMARY_TEXT,
            "border_width": 0,
            "height": height or T.HEIGHT_BUTTON,
            "corner_radius": T.RADIUS_CONTROL,
            "font": T.font(12, "bold"),
        }
    elif variant == "active":
        style = {
            "fg_color": T.ACTIVE_BG,
            "hover_color": T.ACTIVE_HOVER,
            "text_color": T.ACTIVE_TEXT,
            "border_width": 0,
            "height": height or T.HEIGHT_BUTTON,
            "corner_radius": T.RADIUS_CONTROL,
            "font": T.font(11, "bold"),
        }
    elif variant == "soft":
        style = {
            "fg_color": T.NEUTRAL_BG,
            "hover_color": T.NEUTRAL_HOVER,
            "text_color": T.NEUTRAL_TEXT,
            "border_color": T.BORDER_SUBTLE,
            "border_width": 1,
            "height": height or 38,
            "corner_radius": T.RADIUS_CONTROL,
            "font": T.font(11, "bold"),
        }
    elif variant == "danger":
        style = {
            "fg_color": T.DANGER_SOFT_BG,
            "hover_color": T.DANGER_SOFT_HOVER,
            "text_color": T.DANGER_TEXT,
            "border_color": T.DANGER_SOFT_BORDER,
            "border_width": 1,
            "height": height or 38,
            "corner_radius": T.RADIUS_CONTROL,
            "font": T.font(11, "bold"),
        }
    else:  # secondary
        style = {
            "fg_color": T.SURFACE_BG,
            "hover_color": T.SURFACE_SUBTLE,
            "text_color": T.TEXT_PRIMARY,
            "border_color": T.BORDER_STRONG,
            "border_width": 1,
            "height": height or 38,
            "corner_radius": T.RADIUS_CONTROL,
            "font": T.font(11, "bold"),
        }

    style.update(kwargs)
    return ctk.CTkButton(master, text=text, **style)


def RondaEntry(master, height=38, **kwargs):
    """Campo de entrada de texto con borde edge y anillo de foco visible."""
    defaults = {
        "fg_color": T.SURFACE_BG,
        "text_color": T.TEXT_PRIMARY,
        "placeholder_text_color": T.TEXT_MUTED,
        "border_color": T.BORDER_STRONG,
        "border_width": 1,
        "corner_radius": T.RADIUS_CONTROL,
        "height": height,
        "font": T.font(11),
    }
    defaults.update(kwargs)
    ent = ctk.CTkEntry(master, **defaults)
    aplicar_focus_ring(ent, defaults["border_color"])
    return ent


def RondaSelect(master, values, height=38, **kwargs):
    """Selector desplegable adaptado a ambos temas."""
    defaults = {
        "fg_color": T.SURFACE_BG,
        "border_color": T.BORDER_STRONG,
        "border_width": 1,
        "button_color": T.SURFACE_SUBTLE,
        "button_hover_color": T.NEUTRAL_HOVER,
        "dropdown_fg_color": T.SURFACE_BG,
        "dropdown_hover_color": T.SELECTED_BG,
        "dropdown_text_color": T.TEXT_PRIMARY,
        "text_color": T.TEXT_PRIMARY,
        "corner_radius": T.RADIUS_CONTROL,
        "height": height,
        "font": T.font(11),
    }
    defaults.update(kwargs)
    return ctk.CTkComboBox(master, values=values, **defaults)


def RondaStatusBadge(master, text, estado="neutral"):
    """Insignia de estado que combina símbolo + texto + color semántico."""
    mapa = {
        "success": ("●", T.SUCCESS_SOFT_BG, T.SUCCESS_SOFT_BORDER, T.SUCCESS_TEXT),
        "warning": ("▲", T.WARNING_SOFT_BG, T.WARNING_SOFT_BORDER, T.WARNING_TEXT),
        "danger": ("■", T.DANGER_SOFT_BG, T.DANGER_SOFT_BORDER, T.DANGER_TEXT),
        "info": ("◆", T.INFO_SOFT_BG, T.INFO_SOFT_BORDER, T.INFO_TEXT),
        "neutral": ("•", T.SURFACE_SUBTLE, T.BORDER_SUBTLE, T.TEXT_SECONDARY),
    }
    simbolo, bg, bd, fg = mapa.get(estado, mapa["neutral"])
    pill = ctk.CTkFrame(master, fg_color=bg, border_color=bd, border_width=1, corner_radius=12)
    lbl = ctk.CTkLabel(pill, text=f"{simbolo} {text}", font=T.font(10, "bold"), text_color=fg)
    lbl.pack(padx=10, pady=3)
    pill._badge_label = lbl
    return pill


def RondaSectionHeader(master, titulo, subtitulo=""):
    """Encabezado uniforme para módulos y secciones."""
    wrap = ctk.CTkFrame(master, fg_color="transparent")
    left = ctk.CTkFrame(wrap, fg_color="transparent")
    left.pack(side=tk.LEFT, fill=tk.X, expand=True)
    ctk.CTkLabel(left, text=titulo, font=T.font(22, "bold"), text_color=T.TEXT_PRIMARY, anchor="w").pack(anchor="w")
    if subtitulo:
        ctk.CTkLabel(left, text=subtitulo, font=T.font(11), text_color=T.TEXT_MUTED, anchor="w").pack(anchor="w")
    return wrap


class RondaTooltip:
    """Tooltip discreto accesible por puntero y foco de teclado (para nombres largos de productos)."""

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self._tip = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<FocusIn>", self._show, add="+")
        widget.bind("<FocusOut>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _show(self, _event=None):
        if not self.text or self._tip is not None:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.wm_geometry(f"+{x}+{y}")
            lbl = tk.Label(
                tip,
                text=self.text,
                background=T.COAL,
                foreground=T.ON_COAL,
                relief="solid",
                borderwidth=1,
                padx=8,
                pady=4,
                font=T.font(10),
                wraplength=280,
                justify=tk.LEFT,
            )
            lbl.pack()
            self._tip = tip
        except Exception:
            self._tip = None

    def _hide(self, _event=None):
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


def crear_dialogo(parent, titulo, width=460, height=420, resizable=False, focus_restore=None):
    """Crea un diálogo modal centrado con tema Ronda, Escape para cerrar y retorno automático de foco."""
    prev_focus = focus_restore
    if prev_focus is None:
        try:
            prev_focus = parent.focus_get()
        except Exception:
            prev_focus = None

    win = ctk.CTkToplevel(parent)
    win.title(titulo)
    win.configure(fg_color=T.CANVAS_BG)
    win.resizable(resizable, resizable)
    aplicar_icono_ventana(win)
    win.transient(parent)
    win.grab_set()

    win.update_idletasks()
    sw = max(800, win.winfo_screenwidth())
    sh = max(600, win.winfo_screenheight())
    w = min(width, sw - 40)
    h = min(height, sh - 60)
    x = max(0, (sw - w) // 2)
    y = max(12, (sh - h) // 2)
    win.geometry(f"{w}x{h}+{x}+{y}")

    def _cerrar(_event=None):
        try:
            win.destroy()
        finally:
            if prev_focus is not None:
                try:
                    prev_focus.focus_set()
                except Exception:
                    pass

    win._cerrar_seguro = _cerrar
    win.protocol("WM_DELETE_WINDOW", _cerrar)
    win.bind("<Escape>", _cerrar)
    return win


def aplicar_estilos_treeview_global():
    """Configura ttk.Treeview con tokens.json para ambos temas y filas legibles."""
    style = ttk.Style()
    bg = T.resolve(T.SURFACE_BG)
    fg = T.resolve(T.TEXT_PRIMARY)
    head_bg = T.resolve(T.SURFACE_SUBTLE)
    head_fg = T.resolve(T.TEXT_PRIMARY)
    sel_bg = T.resolve(T.SELECTED_BG)
    sel_fg = T.resolve(T.TEXT_PRIMARY)
    border = T.resolve(T.BORDER_SUBTLE)

    style.configure(
        "Treeview",
        background=bg,
        foreground=fg,
        fieldbackground=bg,
        bordercolor=border,
        font=T.font(10),
        rowheight=32,
    )
    style.configure(
        "Treeview.Heading",
        background=head_bg,
        foreground=head_fg,
        bordercolor=border,
        font=T.font(10, "bold"),
        relief="flat",
    )
    style.map(
        "Treeview",
        background=[("selected", sel_bg)],
        foreground=[("selected", sel_fg)],
    )


def aplicar_tags_treeview(tree):
    """Actualiza colores de filas etiquetadas en ttk.Treeview según el tema activo (Día / Noche)."""
    try:
        tree.tag_configure("alerta", background=T.resolve(T.DANGER_SOFT_BG), foreground=T.resolve(T.DANGER_TEXT))
        tree.tag_configure("pendiente", background=T.resolve(T.DANGER_SOFT_BG), foreground=T.resolve(T.DANGER_TEXT))
        tree.tag_configure("faltante", background=T.resolve(T.DANGER_SOFT_BG), foreground=T.resolve(T.DANGER_TEXT))
        tree.tag_configure("egreso", background=T.resolve(T.DANGER_SOFT_BG), foreground=T.resolve(T.DANGER_TEXT))
        tree.tag_configure("ingreso", background=T.resolve(T.SUCCESS_SOFT_BG), foreground=T.resolve(T.SUCCESS_TEXT))
        tree.tag_configure("combo", background=T.resolve(T.SELECTED_BG), foreground=T.resolve(T.WARNING_TEXT))
        tree.tag_configure("nuevo", background=T.resolve(T.SELECTED_BG), foreground=T.resolve(T.WARNING_TEXT))
        tree.tag_configure("pagado", background=T.resolve(T.SURFACE_SUBTLE), foreground=T.resolve(T.TEXT_MUTED))
        tree.tag_configure("cuadrado", background=T.resolve(T.SURFACE_SUBTLE), foreground=T.resolve(T.TEXT_MUTED))
    except Exception:
        pass
