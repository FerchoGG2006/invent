"""
Panel Maestro del Creador / Vendedor para Ronda (estilo Kredia).
Totalmente oculto para el cliente final: se abre únicamente con 5 clics al logo
o Ctrl+Shift+R desde el Login, protegido por PIN Maestro.
Centraliza:
  1. Activación y configuración del local + control de licencias
  2. Generador de códigos de activación firmados offline (HMAC) + usuarios del local
  3. Soporte técnico, respaldos SQLite, limpieza para entrega, Supabase y PIN Maestro
"""
import os
import shutil
import subprocess
import sys
import tkinter as tk
from datetime import date, timedelta
from tkinter import filedialog, messagebox
import webbrowser
import customtkinter as ctk

import database
from utils import licensing
from utils import theme as T
from utils.branding import APP_NAME, BRAND_DARK, BRAND_GOLD_LIGHT
from utils.sync import probar_conexion_supabase
from utils.ui_components import crear_dialogo, mejorar_scroll_frame


BG_CANVAS = T.CANVAS_BG
CARD_BG = T.SURFACE_BG
CARD_BORDER = T.BORDER_SUBTLE
INPUT_BG = T.SURFACE_SUBTLE
INPUT_BORDER = T.BORDER_STRONG
TEXT_PRIMARY = T.TEXT_PRIMARY
TEXT_SECONDARY = T.TEXT_SECONDARY
TEXT_MUTED = T.TEXT_MUTED
ACCENT_GOLD = T.PRIMARY_BG
ACCENT_GOLD_HOVER = T.PRIMARY_HOVER
ACCENT_ON_GOLD = T.PRIMARY_TEXT


def _estilizar_combo_claro(parent, values, height=34):
    return ctk.CTkComboBox(
        parent,
        values=values,
        height=height,
        corner_radius=T.RADIUS_CONTROL,
        fg_color=INPUT_BG,
        border_color=INPUT_BORDER,
        text_color=TEXT_PRIMARY,
        button_color=T.SURFACE_SUBTLE,
        button_hover_color=T.NEUTRAL_HOVER,
        dropdown_fg_color=CARD_BG,
        dropdown_text_color=TEXT_PRIMARY,
        dropdown_hover_color=T.SELECTED_BG,
        font=T.font(10),
    )


def _solicitar_pin_maestro(root):
    """Pide el PIN Maestro antes de abrir el Panel del Creador."""
    autorizado = {"ok": False}

    dlg = crear_dialogo(root, f"{APP_NAME} — Acceso de Creador", width=380, height=260)

    card = ctk.CTkFrame(dlg, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
    card.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

    ctk.CTkLabel(
        card, text="Panel Maestro del Creador", font=T.font(13, "bold"), text_color=TEXT_PRIMARY
    ).pack(anchor=tk.W, padx=18, pady=(16, 2))
    ctk.CTkLabel(
        card, text="Ingresa tu PIN Maestro de distribuidor para continuar.",
        font=T.font(10), text_color=TEXT_MUTED,
    ).pack(anchor=tk.W, padx=18, pady=(0, 12))

    ent_pin = ctk.CTkEntry(
        card, placeholder_text="PIN Maestro", placeholder_text_color=TEXT_MUTED,
        show="•", height=38, corner_radius=T.RADIUS_CONTROL,
        fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(12),
    )
    ent_pin.pack(fill=tk.X, padx=18, pady=(0, 6))
    ent_pin.focus_set()

    lbl_err = ctk.CTkLabel(card, text="", font=T.font(9, "bold"), text_color=T.DANGER_TEXT)
    lbl_err.pack(anchor=tk.W, padx=18, pady=(0, 8))

    def validar(_event=None):
        if licensing.verificar_pin_maestro(ent_pin.get()):
            autorizado["ok"] = True
            dlg.destroy()
        else:
            lbl_err.configure(text="PIN Maestro incorrecto.")
            ent_pin.delete(0, tk.END)
            ent_pin.focus_set()

    ent_pin.bind("<Return>", validar)

    btns = ctk.CTkFrame(card, fg_color="transparent")
    btns.pack(fill=tk.X, padx=18, pady=(0, 14))
    ctk.CTkButton(
        btns, text="Cancelar", width=96, height=38, corner_radius=T.RADIUS_CONTROL,
        fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
        text_color=TEXT_PRIMARY, font=T.font(10, "bold"),
        command=dlg.destroy,
    ).pack(side=tk.LEFT)
    ctk.CTkButton(
        btns, text="Desbloquear", height=38, corner_radius=T.RADIUS_CONTROL,
        fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(10, "bold"),
        command=validar,
    ).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(10, 0))

    root.wait_window(dlg)
    return autorizado["ok"]


def abrir_panel_maestro(app, on_changed=None, on_enter_local=None):
    """Abre el Panel Maestro del Creador protegido por PIN."""
    if not _solicitar_pin_maestro(app.root):
        return

    win = crear_dialogo(app.root, f"{APP_NAME} — Panel Maestro del Creador", width=840, height=625)

    # Encabezado carbón + dorado
    hdr = ctk.CTkFrame(win, fg_color=BRAND_DARK, corner_radius=0, height=58)
    hdr.pack(fill=tk.X)
    hdr.pack_propagate(False)

    hdr_l = ctk.CTkFrame(hdr, fg_color="transparent")
    hdr_l.pack(side=tk.LEFT, padx=18, pady=8)
    ctk.CTkLabel(
        hdr_l, text=f"PANEL MAESTRO DEL CREADOR  •  {APP_NAME.upper()}",
        font=T.font(13, "bold"), text_color=BRAND_GOLD_LIGHT,
    ).pack(anchor=tk.W)
    ctk.CTkLabel(
        hdr_l, text="Licencias offline, códigos firmados, soporte técnico y respaldos (oculto al cliente)",
        font=T.font(9), text_color=T.SIDEBAR_MUTED,
    ).pack(anchor=tk.W)

    local_id = licensing.obtener_o_crear_local_id()
    id_badge = ctk.CTkFrame(hdr, fg_color=T.SIDEBAR_HOVER, corner_radius=8)
    id_badge.pack(side=tk.RIGHT, padx=18, pady=12)
    ctk.CTkLabel(
        id_badge, text=f"ID: {local_id}", font=("Consolas", 10, "bold"), text_color=T.SIDEBAR_MUTED,
    ).pack(padx=10, pady=4)

    # Barra de estado inferior fija
    status_bar = ctk.CTkFrame(win, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=0, height=36)
    status_bar.pack(side=tk.BOTTOM, fill=tk.X)
    status_bar.pack_propagate(False)
    lbl_status = ctk.CTkLabel(
        status_bar, text="Listo. Todos los cambios se aplican de inmediato en este equipo.",
        font=T.font(10, "bold"), text_color=T.SUCCESS_TEXT,
    )
    lbl_status.pack(side=tk.LEFT, padx=16, pady=6)

    def set_status(texto, ok=True):
        lbl_status.configure(text=texto, text_color=T.SUCCESS_TEXT if ok else T.DANGER_TEXT)

    # Pestañas principales
    tabs = ctk.CTkTabview(
        win,
        fg_color=BG_CANVAS,
        segmented_button_fg_color=T.SURFACE_SUBTLE,
        segmented_button_selected_color=BRAND_DARK,
        segmented_button_selected_hover_color=T.SIDEBAR_HOVER,
        segmented_button_unselected_color=(T.TOKENS["themes"]["light"]["muted"], T.TOKENS["themes"]["dark"]["soft"]),
        segmented_button_unselected_hover_color=T.SIDEBAR_DIVIDER,
        text_color=T.ON_COAL,
    )
    tabs.pack(fill=tk.BOTH, expand=True, padx=14, pady=(8, 8))

    tab_local = tabs.add(" Local y Licencia ")
    tab_codigos = tabs.add(" Códigos y Usuarios ")
    tab_soporte = tabs.add(" Soporte y Nube ")

    cfg = database.obtener_configuracion() or {}
    lic = licensing.obtener_estado_licencia()

    # ==========================================================
    # TAB 1: LOCAL Y LICENCIA
    # ==========================================================
    card_local = ctk.CTkFrame(tab_local, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
    card_local.pack(fill=tk.X, padx=4, pady=(4, 8))

    ctk.CTkLabel(card_local, text="Datos del Local Comprador", font=T.font(12, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, padx=14, pady=(10, 6))

    grid_l = ctk.CTkFrame(card_local, fg_color="transparent")
    grid_l.pack(fill=tk.X, padx=14, pady=(0, 8))
    grid_l.columnconfigure(0, weight=1)
    grid_l.columnconfigure(1, weight=1)

    ctk.CTkLabel(grid_l, text="Nombre del Estanco o Resto-bar *", font=T.font(10, "bold"), text_color=TEXT_SECONDARY).grid(row=0, column=0, sticky="w", padx=(0, 8))
    ctk.CTkLabel(grid_l, text="Tipo de Negocio", font=T.font(10, "bold"), text_color=TEXT_SECONDARY).grid(row=0, column=1, sticky="w", padx=(8, 0))

    ent_nombre = ctk.CTkEntry(grid_l, placeholder_text="Ej. Estanco La 33", placeholder_text_color=TEXT_MUTED, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_nombre.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(2, 8))
    if cfg.get("nombre_empresa"):
        ent_nombre.insert(0, cfg["nombre_empresa"])

    combo_tipo = _estilizar_combo_claro(
        grid_l,
        ["Estanco / Resto-bar", "Estanco / Licorera", "Resto-bar / Gastrobar", "Bar / Discoteca", "Otro Comercio"],
    )
    combo_tipo.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(2, 8))
    combo_tipo.set(cfg.get("tipo_negocio", "Estanco / Resto-bar"))

    ctk.CTkLabel(grid_l, text="Propietario", font=T.font(10, "bold"), text_color=TEXT_SECONDARY).grid(row=2, column=0, sticky="w", padx=(0, 8))
    ctk.CTkLabel(grid_l, text="WhatsApp del Dueño (cierres de turno)", font=T.font(10, "bold"), text_color=TEXT_SECONDARY).grid(row=2, column=1, sticky="w", padx=(8, 0))

    ent_prop = ctk.CTkEntry(grid_l, placeholder_text="Nombre del dueño", placeholder_text_color=TEXT_MUTED, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_prop.grid(row=3, column=0, sticky="ew", padx=(0, 8), pady=(2, 8))
    if cfg.get("propietario"):
        ent_prop.insert(0, cfg["propietario"])

    ent_wpp_dueno = ctk.CTkEntry(grid_l, placeholder_text="300 123 4567", placeholder_text_color=TEXT_MUTED, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_wpp_dueno.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(2, 8))
    if cfg.get("whatsapp_dueno"):
        ent_wpp_dueno.insert(0, cfg["whatsapp_dueno"])

    row_extra = ctk.CTkFrame(card_local, fg_color="transparent")
    row_extra.pack(fill=tk.X, padx=14, pady=(0, 10))

    ctk.CTkLabel(row_extra, text="Propina mesas (%):", font=T.font(10, "bold"), text_color=TEXT_SECONDARY).pack(side=tk.LEFT)
    ent_propina = ctk.CTkEntry(row_extra, width=60, height=32, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_propina.pack(side=tk.LEFT, padx=(6, 18))
    ent_propina.insert(0, str(int(cfg.get("propina_porcentaje", 10))))

    def on_tipo_change(val):
        ent_propina.delete(0, tk.END)
        ent_propina.insert(0, "0" if "Licorera" in val else "10")

    combo_tipo.configure(command=on_tipo_change)

    chk_catalogo = ctk.CTkCheckBox(
        row_extra,
        text="Cargar catálogo base Estanco / Resto-bar (27 productos y combos)",
        font=T.font(10, "bold"),
        text_color=TEXT_SECONDARY,
        fg_color=ACCENT_GOLD,
        hover_color=ACCENT_GOLD_HOVER,
        checkmark_color=ACCENT_ON_GOLD,
        border_color=INPUT_BORDER,
    )
    chk_catalogo.pack(side=tk.LEFT)
    if not database.obtener_productos():
        chk_catalogo.select()

    # Card de control de licencia
    card_lic = ctk.CTkFrame(tab_local, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
    card_lic.pack(fill=tk.X, padx=4, pady=(0, 8))

    ctk.CTkLabel(card_lic, text="Control de Licencia de Este Equipo", font=T.font(12, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, padx=14, pady=(10, 6))

    grid_lic = ctk.CTkFrame(card_lic, fg_color="transparent")
    grid_lic.pack(fill=tk.X, padx=14, pady=(0, 6))
    grid_lic.columnconfigure(0, weight=1)
    grid_lic.columnconfigure(1, weight=1)
    grid_lic.columnconfigure(2, weight=1)

    ctk.CTkLabel(grid_lic, text="Estado", font=T.font(10, "bold"), text_color=TEXT_SECONDARY).grid(row=0, column=0, sticky="w", padx=(0, 6))
    ctk.CTkLabel(grid_lic, text="Plan", font=T.font(10, "bold"), text_color=TEXT_SECONDARY).grid(row=0, column=1, sticky="w", padx=6)
    ctk.CTkLabel(grid_lic, text="Vence (YYYY-MM-DD, vacío = Vitalicia)", font=T.font(10, "bold"), text_color=TEXT_SECONDARY).grid(row=0, column=2, sticky="w", padx=(6, 0))

    combo_estado = _estilizar_combo_claro(grid_lic, licensing.ESTADOS_LICENCIA)
    combo_estado.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=2)
    combo_estado.set(lic["estado"] if lic["estado"] in licensing.ESTADOS_LICENCIA else "ACTIVA")

    combo_plan = _estilizar_combo_claro(grid_lic, list(licensing.PLANES_LICENCIA.keys()))
    combo_plan.grid(row=1, column=1, sticky="ew", padx=6, pady=2)
    combo_plan.set(lic["plan"] if lic["plan"] in licensing.PLANES_LICENCIA else "Anual")

    ent_vence = ctk.CTkEntry(grid_lic, placeholder_text="YYYY-MM-DD", placeholder_text_color=TEXT_MUTED, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_vence.grid(row=1, column=2, sticky="ew", padx=(6, 0), pady=2)
    if lic.get("vence"):
        ent_vence.insert(0, lic["vence"])
    elif lic["estado"] == "SIN_ACTIVAR":
        ent_vence.insert(0, (date.today() + timedelta(days=365)).isoformat())

    chips_fecha = ctk.CTkFrame(card_lic, fg_color="transparent")
    chips_fecha.pack(fill=tk.X, padx=14, pady=(2, 10))
    ctk.CTkLabel(chips_fecha, text="Atajos de vigencia:", font=T.font(9, "bold"), text_color=TEXT_MUTED).pack(side=tk.LEFT, padx=(0, 8))

    def set_vigencia(dias, plan_nom, estado_nom="ACTIVA"):
        combo_plan.set(plan_nom)
        combo_estado.set(estado_nom)
        ent_vence.delete(0, tk.END)
        if dias is not None:
            ent_vence.insert(0, (date.today() + timedelta(days=dias)).isoformat())

    for txt, d, pl, est in [
        ("Prueba 7d", 7, "Prueba", "PRUEBA"),
        ("+30 días", 30, "Mensual", "ACTIVA"),
        ("+90 días", 90, "Trimestral", "ACTIVA"),
        ("+1 año", 365, "Anual", "ACTIVA"),
        ("Vitalicia", None, "Vitalicia", "ACTIVA"),
    ]:
        ctk.CTkButton(
            chips_fecha, text=txt, width=78, height=28, corner_radius=8,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=TEXT_PRIMARY, font=T.font(9, "bold"),
            command=lambda dd=d, pp=pl, ee=est: set_vigencia(dd, pp, ee),
        ).pack(side=tk.LEFT, padx=3)

    def _guardar_local_y_licencia(silencioso=False):
        nombre = ent_nombre.get().strip() or "Mi Estanco / Bar"
        try:
            propina_val = float(ent_propina.get() or 10)
        except ValueError:
            propina_val = 10.0

        vence_txt = ent_vence.get().strip()
        if vence_txt:
            try:
                date.fromisoformat(vence_txt)
            except ValueError:
                set_status("Formato de fecha inválido. Usa YYYY-MM-DD o déjalo vacío.", ok=False)
                return False

        cfg_prev = database.obtener_configuracion() or {}
        database.guardar_configuracion(
            nombre_empresa=nombre,
            propietario=ent_prop.get().strip(),
            telefono=cfg_prev.get("telefono", ""),
            direccion=cfg_prev.get("direccion", ""),
            mensaje_ticket=cfg_prev.get("mensaje_ticket", "¡Gracias por su visita!"),
            impresora_ticket=cfg_prev.get("impresora_ticket", ""),
            pais_operacion=cfg_prev.get("pais_operacion", "Colombia"),
            supabase_url=cfg_prev.get("supabase_url", ""),
            supabase_key=cfg_prev.get("supabase_key", ""),
            tema=cfg_prev.get("tema", "Light"),
            whatsapp_dueno=ent_wpp_dueno.get().strip(),
            propina_porcentaje=propina_val,
            tipo_negocio=combo_tipo.get(),
        )
        if chk_catalogo.get() == 1:
            database.cargar_plantilla_estanco_bar()

        licensing.guardar_licencia_manual(combo_estado.get(), combo_plan.get(), vence_txt)

        if database.obtener_cantidad_usuarios() == 0:
            database.crear_usuario("admin", "1234", "Administrador", nombre=ent_prop.get().strip() or "Administrador")

        app.config = database.obtener_configuracion()
        app.cargar_datos()
        if not silencioso:
            set_status(f"Local '{nombre}' guardado ({combo_estado.get()} · {combo_plan.get()}). Si era nuevo, se creó admin / 1234.")
        if on_changed:
            on_changed(f"Local '{nombre}' actualizado desde Panel Maestro.")
        return True

    def _entrar_al_local_ahora():
        if not _guardar_local_y_licencia(silencioso=True):
            return
        admin_usr = database.obtener_primer_administrador()
        if not admin_usr:
            database.crear_usuario("admin", "1234", "Administrador", nombre="Administrador")
            admin_usr = database.obtener_primer_administrador()
        win.destroy()
        if on_enter_local and admin_usr:
            on_enter_local(admin_usr)

    btns_t1 = ctk.CTkFrame(tab_local, fg_color="transparent")
    btns_t1.pack(fill=tk.X, padx=4, pady=(4, 4))

    ctk.CTkButton(
        btns_t1, text="Guardar y Activar Local", height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL,
        fg_color=ACCENT_GOLD, hover_color=ACCENT_GOLD_HOVER, text_color=ACCENT_ON_GOLD, font=T.font(11, "bold"),
        command=_guardar_local_y_licencia,
    ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

    ctk.CTkButton(
        btns_t1, text="Entrar al Local Ahora (Demo / Soporte)", height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL,
        fg_color=BRAND_DARK, hover_color=T.SIDEBAR_HOVER, text_color=BRAND_GOLD_LIGHT, font=T.font(11, "bold"),
        command=_entrar_al_local_ahora,
    ).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(6, 0))

    # ==========================================================
    # TAB 2: CÓDIGOS FIRMADOS Y USUARIOS
    # ==========================================================
    card_gen = ctk.CTkFrame(tab_codigos, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
    card_gen.pack(fill=tk.X, padx=4, pady=(4, 8))

    ctk.CTkLabel(
        card_gen, text="Generador de Códigos de Activación Offline (Firmados HMAC)",
        font=T.font(12, "bold"), text_color=TEXT_PRIMARY,
    ).pack(anchor=tk.W, padx=14, pady=(10, 2))
    ctk.CTkLabel(
        card_gen, text="Genera un código desde tu PC y envíalo por WhatsApp al cliente para activar o renovar su Ronda sin internet.",
        font=T.font(9), text_color=TEXT_MUTED,
    ).pack(anchor=tk.W, padx=14, pady=(0, 8))

    row_gen = ctk.CTkFrame(card_gen, fg_color="transparent")
    row_gen.pack(fill=tk.X, padx=14, pady=(0, 8))

    combo_gen_plan = _estilizar_combo_claro(row_gen, list(licensing.PLANES_LICENCIA.keys()))
    combo_gen_plan.configure(width=130)
    combo_gen_plan.pack(side=tk.LEFT, padx=(0, 8))
    combo_gen_plan.set("Anual")

    ent_gen_code = ctk.CTkEntry(
        row_gen, placeholder_text="Haz clic en Generar Código...", placeholder_text_color=TEXT_MUTED,
        height=34, corner_radius=T.RADIUS_CONTROL,
        fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=("Consolas", 11, "bold"),
    )
    ent_gen_code.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

    gen_meta = {"codigo": "", "plan": "Anual", "vence": ""}

    def generar_codigo():
        plan_sel = combo_gen_plan.get()
        codigo, vence_iso = licensing.generar_codigo_activacion(plan=plan_sel)
        gen_meta.update({"codigo": codigo, "plan": plan_sel, "vence": vence_iso})
        ent_gen_code.delete(0, tk.END)
        ent_gen_code.insert(0, codigo)
        vence_lbl = vence_iso if vence_iso else "Sin vencimiento"
        set_status(f"Código generado ({plan_sel} · {vence_lbl}): {codigo}")

    ctk.CTkButton(
        row_gen, text="Generar Código", width=136, height=34, corner_radius=T.RADIUS_CONTROL,
        fg_color=ACCENT_GOLD, hover_color=ACCENT_GOLD_HOVER, text_color=ACCENT_ON_GOLD, font=T.font(10, "bold"),
        command=generar_codigo,
    ).pack(side=tk.RIGHT)

    row_gen_act = ctk.CTkFrame(card_gen, fg_color="transparent")
    row_gen_act.pack(fill=tk.X, padx=14, pady=(0, 10))

    def copiar_codigo():
        c = ent_gen_code.get().strip()
        if not c:
            set_status("Genera un código primero.", ok=False)
            return
        win.clipboard_clear()
        win.clipboard_append(c)
        set_status(f"Código {c} copiado al portapapeles.")

    def enviar_codigo_wpp():
        c = ent_gen_code.get().strip()
        if not c:
            set_status("Genera un código primero.", ok=False)
            return
        url = licensing.build_activation_code_whatsapp_url(
            c, gen_meta["plan"], gen_meta["vence"], ent_nombre.get().strip()
        )
        webbrowser.open(url)
        set_status("Se abrió WhatsApp con el mensaje listo para enviar al cliente.")

    def aplicar_codigo_aqui():
        c = ent_gen_code.get().strip()
        if not c:
            set_status("Genera o pega un código primero.", ok=False)
            return
        ok, info = licensing.validar_codigo_activacion(c)
        if not ok:
            set_status(info, ok=False)
            return
        licensing.guardar_licencia_manual(info["estado"], info["plan"], info["vence"], info["codigo"])
        combo_estado.set(info["estado"])
        combo_plan.set(info["plan"])
        ent_vence.delete(0, tk.END)
        if info["vence"]:
            ent_vence.insert(0, info["vence"])
        set_status(f"Código aplicado en este equipo ({info['plan']}).")
        if on_changed:
            on_changed(f"Licencia {info['plan']} aplicada en este equipo.")

    ctk.CTkButton(
        row_gen_act, text="Copiar", width=96, height=32, corner_radius=T.RADIUS_CONTROL,
        fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
        text_color=TEXT_PRIMARY, font=T.font(10, "bold"),
        command=copiar_codigo,
    ).pack(side=tk.LEFT, padx=(0, 6))
    ctk.CTkButton(
        row_gen_act, text="Enviar por WhatsApp", width=160, height=32, corner_radius=T.RADIUS_CONTROL,
        fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
        text_color=T.SUCCESS_TEXT, font=T.font(10, "bold"),
        command=enviar_codigo_wpp,
    ).pack(side=tk.LEFT, padx=(0, 6))
    ctk.CTkButton(
        row_gen_act, text="Aplicar a este equipo", width=165, height=32, corner_radius=T.RADIUS_CONTROL,
        fg_color=BRAND_DARK, hover_color=T.SIDEBAR_HOVER, text_color=BRAND_GOLD_LIGHT, font=T.font(10, "bold"),
        command=aplicar_codigo_aqui,
    ).pack(side=tk.LEFT)

    # Gestión de usuarios del local
    card_usr = ctk.CTkFrame(tab_codigos, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
    card_usr.pack(fill=tk.BOTH, expand=True, padx=4, pady=(0, 4))

    hdr_u = ctk.CTkFrame(card_usr, fg_color="transparent")
    hdr_u.pack(fill=tk.X, padx=14, pady=(10, 6))
    ctk.CTkLabel(hdr_u, text="Usuarios del Local (Crear / Restablecer Contraseña)", font=T.font(12, "bold"), text_color=TEXT_PRIMARY).pack(side=tk.LEFT)

    def crear_combo_usuarios():
        c1 = database.crear_usuario("admin", "1234", "Administrador", "Administrador")
        c2 = database.crear_usuario("caja", "1234", "Cajero", "Caja Principal")
        refrescar_usuarios()
        if c1 or c2:
            set_status("Usuarios rápidos listos: admin / 1234 (Admin) y caja / 1234 (Cajero).")
        else:
            set_status("Los usuarios 'admin' y 'caja' ya existen en este local.")

    ctk.CTkButton(
        hdr_u, text="Crear Admin + Cajero (1234)", height=30, corner_radius=8,
        fg_color=T.WARNING_SOFT_BG, hover_color=T.ACCENT_SOFT_HOVER,
        border_color=T.WARNING_SOFT_BORDER, border_width=1,
        text_color=T.WARNING_TEXT, font=T.font(9, "bold"),
        command=crear_combo_usuarios,
    ).pack(side=tk.RIGHT)

    row_new_u = ctk.CTkFrame(card_usr, fg_color="transparent")
    row_new_u.pack(fill=tk.X, padx=14, pady=(0, 6))

    ent_u_new = ctk.CTkEntry(row_new_u, placeholder_text="Usuario", placeholder_text_color=TEXT_MUTED, width=130, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_u_new.pack(side=tk.LEFT, padx=(0, 6))
    ent_p_new = ctk.CTkEntry(row_new_u, placeholder_text="Clave / PIN", placeholder_text_color=TEXT_MUTED, width=120, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_p_new.pack(side=tk.LEFT, padx=(0, 6))
    ent_n_new = ctk.CTkEntry(row_new_u, placeholder_text="Nombre visible", placeholder_text_color=TEXT_MUTED, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_n_new.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    combo_r_new = _estilizar_combo_claro(row_new_u, ["Administrador", "Cajero", "Mesero"], height=34)
    combo_r_new.configure(width=125)
    combo_r_new.pack(side=tk.LEFT, padx=(0, 6))
    combo_r_new.set("Administrador")

    lista_usr = ctk.CTkScrollableFrame(card_usr, fg_color=INPUT_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_CONTROL, height=130)
    mejorar_scroll_frame(lista_usr, ancho=7)
    lista_usr.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 10))

    def reset_clave_dialog(uid, username):
        dlg_r = ctk.CTkInputDialog(text=f"Nueva contraseña / PIN para '{username}' (mín. 4 caracteres):", title="Restablecer Contraseña")
        nueva = dlg_r.get_input()
        if nueva is None:
            return
        if len(nueva.strip()) < 4:
            set_status("La nueva contraseña debe tener al menos 4 caracteres.", ok=False)
            return
        database.cambiar_clave_usuario(uid, nueva.strip())
        set_status(f"Contraseña de '{username}' restablecida correctamente.")

    def refrescar_usuarios():
        for w in lista_usr.winfo_children():
            w.destroy()
        usuarios = database.obtener_usuarios()
        if not usuarios:
            ctk.CTkLabel(lista_usr, text="Aún no hay usuarios creados en este equipo.", font=T.font(10), text_color=TEXT_MUTED).pack(pady=14)
            return
        for uid, uname, rol, nom in usuarios:
            row = ctk.CTkFrame(lista_usr, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=8)
            row.pack(fill=tk.X, pady=3, padx=2)
            ctk.CTkLabel(
                row, text=f"{uname}  ({rol})  —  {nom}",
                font=T.font(10, "bold"), text_color=TEXT_PRIMARY,
            ).pack(side=tk.LEFT, padx=10, pady=6)
            ctk.CTkButton(
                row, text="Resetear clave", width=115, height=28, corner_radius=6,
                fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
                text_color=TEXT_PRIMARY, font=T.font(9, "bold"),
                command=lambda u_id=uid, u_n=uname: reset_clave_dialog(u_id, u_n),
            ).pack(side=tk.RIGHT, padx=8, pady=4)

    def crear_usuario_nuevo():
        u = ent_u_new.get().strip()
        p = ent_p_new.get().strip()
        n = ent_n_new.get().strip() or u
        r = combo_r_new.get()
        if not u or len(p) < 4:
            set_status("Ingresa usuario y contraseña de al menos 4 caracteres.", ok=False)
            return
        if database.crear_usuario(u, p, r, nombre=n):
            ent_u_new.delete(0, tk.END)
            ent_p_new.delete(0, tk.END)
            ent_n_new.delete(0, tk.END)
            refrescar_usuarios()
            set_status(f"Usuario '{u}' ({r}) creado correctamente.")
            if on_changed:
                on_changed()
        else:
            set_status(f"El usuario '{u}' ya existe.", ok=False)

    ctk.CTkButton(
        row_new_u, text="+ Crear", width=80, height=34, corner_radius=T.RADIUS_CONTROL,
        fg_color=ACCENT_GOLD, hover_color=ACCENT_GOLD_HOVER, text_color=ACCENT_ON_GOLD, font=T.font(10, "bold"),
        command=crear_usuario_nuevo,
    ).pack(side=tk.RIGHT)

    refrescar_usuarios()

    # ==========================================================
    # TAB 3: SOPORTE TÉCNICO, RESPALDOS Y NUBE (OCULTO AL CLIENTE)
    # ==========================================================
    scroll_sop = ctk.CTkScrollableFrame(tab_soporte, fg_color="transparent")
    mejorar_scroll_frame(scroll_sop, ancho=8)
    scroll_sop.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

    # Card 1: Respaldos y mantenimiento
    card_bk = ctk.CTkFrame(scroll_sop, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
    card_bk.pack(fill=tk.X, padx=4, pady=(2, 8))

    ctk.CTkLabel(card_bk, text="Respaldos SQLite y Mantenimiento del Equipo", font=T.font(12, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, padx=14, pady=(10, 2))
    ctk.CTkLabel(card_bk, text=f"Base de datos activa: {os.path.abspath(database.DB_NAME)}", font=("Consolas", 9), text_color=TEXT_MUTED).pack(anchor=tk.W, padx=14, pady=(0, 8))

    row_bk = ctk.CTkFrame(card_bk, fg_color="transparent")
    row_bk.pack(fill=tk.X, padx=14, pady=(0, 10))

    def respaldar_bd():
        ruta = filedialog.asksaveasfilename(
            parent=win,
            defaultextension=".db",
            filetypes=[("Base de Datos SQLite", "*.db")],
            title="Guardar Respaldo de Ronda",
            initialfile=f"respaldo_ronda_{date.today().isoformat()}.db",
        )
        if not ruta:
            return
        try:
            shutil.copy2(database.DB_NAME, ruta)
            set_status(f"Respaldo guardado en {ruta}")
        except Exception as exc:
            set_status(f"Error respaldando BD: {exc}", ok=False)

    def restaurar_bd():
        ruta = filedialog.askopenfilename(
            parent=win,
            filetypes=[("Base de Datos SQLite", "*.db")],
            title="Seleccionar Respaldo (.db) para Restaurar",
        )
        if not ruta:
            return
        if not messagebox.askyesno("Confirmar Restauración", "Se creará una copia .bak de seguridad y se restaurará el archivo elegido. ¿Continuar?", parent=win):
            return
        try:
            if os.path.exists(database.DB_NAME):
                shutil.copy2(database.DB_NAME, database.DB_NAME + ".bak")
            shutil.copy2(ruta, database.DB_NAME)
            database.init_db()
            app.config = database.obtener_configuracion()
            app.cargar_datos()
            refrescar_usuarios()
            set_status("Base de datos restaurada correctamente (respaldo previo en .bak).")
            if on_changed:
                on_changed("Base de datos restaurada desde Panel Maestro.")
        except Exception as exc:
            set_status(f"Error restaurando BD: {exc}", ok=False)

    def abrir_carpeta_datos():
        carpeta = os.path.dirname(os.path.abspath(database.DB_NAME))
        try:
            if sys.platform.startswith("win"):
                os.startfile(carpeta)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", carpeta])
            else:
                subprocess.Popen(["xdg-open", carpeta])
            set_status(f"Carpeta abierta: {carpeta}")
        except Exception as exc:
            set_status(f"No se pudo abrir la carpeta: {exc}", ok=False)

    def vaciar_para_entrega():
        if not messagebox.askyesno(
            "Entregar Equipo Limpio",
            "¿Vaciar ventas, mesas, inventario, créditos y turnos de prueba?\n\n"
            "En el siguiente paso podrás elegir si también borras la configuración/licencia.",
            parent=win,
        ):
            return
        borrar_todo = messagebox.askyesno(
            "Dejar Sin Activar",
            "¿Borrar también los datos de empresa, usuarios y licencia (como recién instalado)?",
            parent=win,
        )
        try:
            database.reiniciar_base_datos()
            if borrar_todo:
                database.eliminar_configuracion()
                database.eliminar_usuarios()
                for mk in (
                    licensing.META_LICENSE_STATUS,
                    licensing.META_LICENSE_PLAN,
                    licensing.META_LICENSE_EXPIRES,
                    licensing.META_LICENSE_CODE,
                ):
                    database.eliminar_meta(mk)
                licensing.limpiar_credenciales_recordadas()
            app.config = database.obtener_configuracion()
            app.cargar_datos()
            refrescar_usuarios()
            set_status("Datos limpiados correctamente.")
            if on_changed:
                on_changed("Sistema limpiado para entrega.")
        except Exception as exc:
            set_status(f"Error al vaciar datos: {exc}", ok=False)

    for txt, color, hov, fg, bd, cmd in [
        ("Respaldar BD", T.ACTIVE_BG, T.ACTIVE_HOVER, T.ACTIVE_TEXT, T.ACTIVE_BG, respaldar_bd),
        ("Restaurar BD", T.NEUTRAL_BG, T.NEUTRAL_HOVER, TEXT_PRIMARY, T.BORDER_SUBTLE, restaurar_bd),
        ("Abrir Carpeta", T.NEUTRAL_BG, T.NEUTRAL_HOVER, TEXT_PRIMARY, T.BORDER_SUBTLE, abrir_carpeta_datos),
        ("Vaciar Pruebas", T.DANGER_SOFT_BG, T.DANGER_SOFT_HOVER, T.DANGER_TEXT, T.DANGER_SOFT_BORDER, vaciar_para_entrega),
    ]:
        ctk.CTkButton(
            row_bk, text=txt, height=36, corner_radius=T.RADIUS_CONTROL,
            fg_color=color, hover_color=hov, border_color=bd, border_width=1,
            text_color=fg, font=T.font(10, "bold"),
            command=cmd,
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)

    # Card 2: Nube Supabase (oculto al cliente)
    card_sb = ctk.CTkFrame(scroll_sop, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
    card_sb.pack(fill=tk.X, padx=4, pady=(0, 8))

    ctk.CTkLabel(card_sb, text="Sincronización Nube (Supabase — Exclusivo del Creador)", font=T.font(12, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, padx=14, pady=(10, 6))

    grid_sb = ctk.CTkFrame(card_sb, fg_color="transparent")
    grid_sb.pack(fill=tk.X, padx=14, pady=(0, 8))
    grid_sb.columnconfigure(0, weight=1)
    grid_sb.columnconfigure(1, weight=1)

    ctk.CTkLabel(grid_sb, text="Supabase URL", font=T.font(9, "bold"), text_color=TEXT_SECONDARY).grid(row=0, column=0, sticky="w", padx=(0, 6))
    ctk.CTkLabel(grid_sb, text="Supabase Anon / Publishable Key", font=T.font(9, "bold"), text_color=TEXT_SECONDARY).grid(row=0, column=1, sticky="w", padx=(6, 0))

    ent_sb_url = ctk.CTkEntry(grid_sb, placeholder_text="https://tu-proyecto.supabase.co", placeholder_text_color=TEXT_MUTED, height=32, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_sb_url.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=2)
    if cfg.get("supabase_url"):
        ent_sb_url.insert(0, cfg["supabase_url"])

    ent_sb_key = ctk.CTkEntry(grid_sb, placeholder_text="sb_publishable_...", placeholder_text_color=TEXT_MUTED, height=32, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_sb_key.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=2)
    if cfg.get("supabase_key"):
        ent_sb_key.insert(0, cfg["supabase_key"])

    row_sb_btn = ctk.CTkFrame(card_sb, fg_color="transparent")
    row_sb_btn.pack(fill=tk.X, padx=14, pady=(0, 10))

    def probar_sb():
        u, k = ent_sb_url.get().strip(), ent_sb_key.get().strip()
        if not u or not k:
            set_status("Ingresa URL y Key de Supabase para probar.", ok=False)
            return
        ok_sb, msg_sb = probar_conexion_supabase(u, k)
        set_status("Conexión a Supabase exitosa." if ok_sb else f"Error Supabase: {msg_sb}", ok=ok_sb)

    def guardar_sb():
        c = database.obtener_configuracion()
        if not c:
            set_status("Guarda primero el local en la pestaña Local y Licencia.", ok=False)
            return
        database.guardar_configuracion(
            c["nombre_empresa"], c["propietario"], c["telefono"], c["direccion"],
            c["mensaje_ticket"], c["impresora_ticket"], c["pais_operacion"],
            ent_sb_url.get().strip(), ent_sb_key.get().strip(), c["tema"],
            c.get("whatsapp_dueno", ""), c.get("propina_porcentaje", 10.0), c.get("tipo_negocio", "Estanco / Resto-bar"),
        )
        app.config = database.obtener_configuracion()
        set_status("Credenciales de Supabase guardadas correctamente.")

    ctk.CTkButton(
        row_sb_btn, text="Probar Conexión", width=140, height=34, corner_radius=T.RADIUS_CONTROL,
        fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
        text_color=TEXT_PRIMARY, font=T.font(10, "bold"),
        command=probar_sb,
    ).pack(side=tk.LEFT, padx=(0, 8))
    ctk.CTkButton(
        row_sb_btn, text="Guardar Nube", width=130, height=34, corner_radius=T.RADIUS_CONTROL,
        fg_color=ACCENT_GOLD, hover_color=ACCENT_GOLD_HOVER, text_color=ACCENT_ON_GOLD, font=T.font(10, "bold"),
        command=guardar_sb,
    ).pack(side=tk.LEFT)

    # Card 3: Seguridad del Creador (PIN Maestro + WhatsApp comercial)
    card_sec = ctk.CTkFrame(scroll_sop, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
    card_sec.pack(fill=tk.X, padx=4, pady=(0, 8))

    ctk.CTkLabel(card_sec, text="Seguridad del Creador y Contacto Comercial", font=T.font(12, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, padx=14, pady=(10, 6))

    row_sec = ctk.CTkFrame(card_sec, fg_color="transparent")
    row_sec.pack(fill=tk.X, padx=14, pady=(0, 12))

    ent_pin_new = ctk.CTkEntry(row_sec, placeholder_text="Nuevo PIN Maestro (mín. 4)", placeholder_text_color=TEXT_MUTED, show="•", width=185, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_pin_new.pack(side=tk.LEFT, padx=(0, 6))

    def actualizar_pin():
        ok_p, msg_p = licensing.cambiar_pin_maestro(ent_pin_new.get())
        set_status(msg_p, ok=ok_p)
        if ok_p:
            ent_pin_new.delete(0, tk.END)

    ctk.CTkButton(
        row_sec, text="Cambiar PIN", width=108, height=34, corner_radius=T.RADIUS_CONTROL,
        fg_color=BRAND_DARK, hover_color=T.SIDEBAR_HOVER, text_color=BRAND_GOLD_LIGHT, font=T.font(10, "bold"),
        command=actualizar_pin,
    ).pack(side=tk.LEFT, padx=(0, 16))

    ent_wpp_vend = ctk.CTkEntry(row_sec, placeholder_text="WhatsApp comercial", placeholder_text_color=TEXT_MUTED, width=165, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10))
    ent_wpp_vend.pack(side=tk.LEFT, padx=(0, 6))
    ent_wpp_vend.insert(0, licensing.obtener_whatsapp_vendedor())

    def actualizar_wpp():
        licensing.guardar_whatsapp_vendedor(ent_wpp_vend.get())
        set_status(f"WhatsApp comercial actualizado a {licensing.formatear_whatsapp_vendedor()}.")

    ctk.CTkButton(
        row_sec, text="Guardar WhatsApp", width=136, height=34, corner_radius=T.RADIUS_CONTROL,
        fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, font=T.font(10, "bold"),
        command=actualizar_wpp,
    ).pack(side=tk.LEFT)
