"""
Módulo de Configuración del Local, Autorización de Administrador y Control de Sesión de Ronda.
Estilizado con tokens.json (utils/theme.py) y retorno automático de foco en diálogos.
"""
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import database
from utils.branding import APP_NAME, BRAND_DARK, BRAND_GOLD_LIGHT, aplicar_icono_ventana
from utils import theme as T
from utils.ui_components import crear_dialogo


PAISES_OPERACION = [
    "Colombia",
    "Colombia (Impoconsumo 8%)",
    "Colombia (IVA 19%)",
    "Chile",
    "México",
    "Argentina",
    "Otro / Ninguno (Solo local)",
]

TIPOS_NEGOCIO = [
    "Estanco / Resto-bar",
    "Estanco / Licorera",
    "Resto-bar / Gastrobar",
    "Bar / Discoteca",
    "Otro Comercio",
]


def _traer_al_frente(win):
    """Asegura que la ventana aparezca al frente en Windows 11."""
    try:
        win.lift()
        win.attributes("-topmost", True)
        win.focus_force()
        win.after(300, lambda: win.attributes("-topmost", False) if win.winfo_exists() else None)
    except Exception:
        pass


def solicitar_autorizacion_admin(app, motivo="Esta acción requiere autorización de Administrador"):
    """
    Si el usuario actual ya es Administrador, autoriza de inmediato.
    Si es Cajero/Mesero, solicita credenciales de un Administrador en un modal.
    Retorna (autorizado: bool, nombre_admin: str).
    """
    if getattr(app, "current_user", None) and app.current_user.get("rol") == "Administrador":
        return True, app.current_user.get("usuario", "Admin")

    resultado = {"ok": False, "admin": ""}

    win = crear_dialogo(app.root, f"{APP_NAME} — Autorización", 400, 335)

    header = ctk.CTkFrame(win, fg_color=T.COAL, corner_radius=0, height=54)
    header.pack(fill=tk.X)
    header.pack_propagate(False)
    ctk.CTkLabel(header, text="AUTORIZACIÓN DE ADMINISTRADOR", font=T.font(12, "bold"), text_color=T.GOLD).pack(pady=15)

    ctk.CTkLabel(
        win, text=motivo, font=T.font(10, "italic"),
        text_color=T.TEXT_SECONDARY, wraplength=350, justify=tk.CENTER
    ).pack(pady=(12, 6), padx=16)

    frame_f = ctk.CTkFrame(win, fg_color="transparent")
    frame_f.pack(fill=tk.X, padx=28)

    ctk.CTkLabel(frame_f, text="Usuario Administrador:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, pady=(4, 2))
    ent_u = ctk.CTkEntry(frame_f, height=36, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
    ent_u.pack(fill=tk.X, pady=(0, 8))
    ent_u.focus_set()

    ctk.CTkLabel(frame_f, text="Contraseña / PIN:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, pady=(2, 2))
    ent_p = ctk.CTkEntry(frame_f, height=36, show="•", fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
    ent_p.pack(fill=tk.X, pady=(0, 16))

    def validar(_event=None):
        u = ent_u.get().strip()
        p = ent_p.get().strip()
        if not u or not p:
            messagebox.showwarning("Atención", "Ingresa usuario y contraseña de administrador.", parent=win)
            return
        usr = database.verificar_usuario(u, p)
        if not usr or usr.get("rol") != "Administrador":
            messagebox.showerror("No Autorizado", "Credenciales incorrectas o el usuario no es Administrador.", parent=win)
            ent_p.delete(0, tk.END)
            ent_p.focus_set()
            return
        resultado["ok"] = True
        resultado["admin"] = usr["usuario"]
        win._cerrar_seguro()

    ent_u.bind("<Return>", lambda _e: ent_p.focus_set())
    ent_p.bind("<Return>", validar)

    btns = ctk.CTkFrame(frame_f, fg_color="transparent")
    btns.pack(fill=tk.X)
    ctk.CTkButton(btns, text="Cancelar", width=114, height=40, corner_radius=T.RADIUS_CONTROL, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=win._cerrar_seguro).pack(side=tk.LEFT)
    ctk.CTkButton(btns, text="Autorizar", width=168, height=40, corner_radius=T.RADIUS_CONTROL, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(11, "bold"), command=validar).pack(side=tk.RIGHT)

    app.root.wait_window(win)
    return resultado["ok"], resultado["admin"]


def mostrar_configuracion_inicial(app):
    """Compatibilidad: dirige a la vista principal de acceso."""
    app.mostrar_vista_login()


def mostrar_registro_administrador(app):
    """Compatibilidad: dirige a la vista principal de acceso."""
    app.mostrar_vista_login()


def mostrar_login(app):
    """Muestra la vista de Login embebida dentro de la ventana principal."""
    app.mostrar_vista_login()


def mostrar_splash(app, _config=None):
    """Compatibilidad: abre directo la vista de Login sin demoras."""
    app.mostrar_vista_login()


def cerrar_sesion(app):
    """Cierra la sesión actual y vuelve al Login dentro de la misma ventana."""
    if messagebox.askyesno("Cerrar Sesión", "¿Estás seguro de que deseas cerrar sesión?"):
        app.current_user = None
        app.usuario_actual_id = None
        app.mostrar_vista_login()


def mostrar_editar_configuracion(app):
    """Ventana compacta de configuración del local para el dueño/Administrador."""
    ok_admin, _ = solicitar_autorizacion_admin(app, "Modificar la configuración del local requiere permisos de Administrador.")
    if not ok_admin:
        return

    from utils.printer import obtener_impresoras_sistema

    edit_win = crear_dialogo(app.root, f"{APP_NAME} — Configuración del Local", 640, 570)

    # Header carbón + oro
    frame_header = ctk.CTkFrame(edit_win, fg_color=BRAND_DARK, corner_radius=0, height=56)
    frame_header.pack(fill=tk.X)
    frame_header.pack_propagate(False)
    ctk.CTkLabel(
        frame_header, text=f"{APP_NAME.upper()}  •  CONFIGURACIÓN DEL LOCAL",
        font=T.font(13, "bold"), text_color=BRAND_GOLD_LIGHT,
    ).pack(side=tk.LEFT, padx=20, pady=15)

    # Footer fijo abajo
    footer = ctk.CTkFrame(edit_win, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=0, height=62)
    footer.pack(side=tk.BOTTOM, fill=tk.X)
    footer.pack_propagate(False)

    # Contenido principal en 2 columnas limpias
    card = ctk.CTkFrame(edit_win, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
    card.pack(fill=tk.BOTH, expand=True, padx=18, pady=14)

    grid = ctk.CTkFrame(card, fg_color="transparent")
    grid.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)
    grid.columnconfigure(0, weight=1)
    grid.columnconfigure(1, weight=1)

    cfg = app.config or {}

    def crear_campo(row, col, label_txt, valor_inicial, placeholder=""):
        px = (0, 8) if col == 0 else (8, 0)
        ctk.CTkLabel(grid, text=label_txt, font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=row * 2, column=col, sticky="w", padx=px, pady=(4, 2))
        ent = ctk.CTkEntry(
            grid, placeholder_text=placeholder, height=34, corner_radius=8,
            fg_color=T.SURFACE_BG, text_color=T.TEXT_PRIMARY,
            border_color=T.BORDER_STRONG, font=T.font(10),
        )
        ent.grid(row=row * 2 + 1, column=col, sticky="ew", padx=px, pady=(0, 6))
        if valor_inicial:
            ent.insert(0, valor_inicial)
        return ent

    ent_nombre = crear_campo(0, 0, "Nombre del Negocio *", cfg.get("nombre_empresa", ""), "Ej. Estanco La 23")
    ent_prop = crear_campo(0, 1, "Propietario", cfg.get("propietario", ""), "Nombre del dueño")
    ent_tel = crear_campo(1, 0, "Teléfono del Local", cfg.get("telefono", ""), "Ej. 300 123 4567")
    ent_wpp = crear_campo(1, 1, "WhatsApp del Dueño (cierres)", cfg.get("whatsapp_dueno", ""), "300 123 4567")
    ent_dir = crear_campo(2, 0, "Dirección del Local", cfg.get("direccion", ""), "Ej. Cra 33 # 45-12")
    ent_propina = crear_campo(2, 1, "Propina Sugerida en Mesas (%)", str(int(cfg.get("propina_porcentaje", 10))), "10")

    ctk.CTkLabel(grid, text="Mensaje al Pie del Comprobante", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 2))
    ent_msg = ctk.CTkEntry(
        grid, placeholder_text="¡Gracias por su visita!", height=34, corner_radius=8,
        fg_color=T.SURFACE_BG, text_color=T.TEXT_PRIMARY,
        border_color=T.BORDER_STRONG, font=T.font(10),
    )
    ent_msg.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(0, 6))
    ent_msg.insert(0, cfg.get("mensaje_ticket", "¡Gracias por su visita!"))

    ctk.CTkLabel(grid, text="Tipo de Negocio", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=8, column=0, sticky="w", padx=(0, 8), pady=(4, 2))
    ctk.CTkLabel(grid, text="País / Régimen Fiscal", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=8, column=1, sticky="w", padx=(8, 0), pady=(4, 2))

    combo_tipo = ctk.CTkComboBox(grid, values=TIPOS_NEGOCIO, font=T.font(10), height=34, corner_radius=8, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
    combo_tipo.grid(row=9, column=0, sticky="ew", padx=(0, 8), pady=(0, 6))
    combo_tipo.set(cfg.get("tipo_negocio", "Estanco / Resto-bar"))

    combo_pais = ctk.CTkComboBox(grid, values=PAISES_OPERACION, font=T.font(10), height=34, corner_radius=8, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
    combo_pais.grid(row=9, column=1, sticky="ew", padx=(8, 0), pady=(0, 6))
    pais_actual = cfg.get("pais_operacion", "Colombia")
    combo_pais.set(pais_actual if pais_actual in PAISES_OPERACION else "Colombia")

    ctk.CTkLabel(grid, text="Impresora Térmica", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=10, column=0, sticky="w", padx=(0, 8), pady=(4, 2))
    ctk.CTkLabel(grid, text="Tema Visual del Espacio de Trabajo", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=10, column=1, sticky="w", padx=(8, 0), pady=(4, 2))

    imp_box = ctk.CTkFrame(grid, fg_color="transparent")
    imp_box.grid(row=11, column=0, sticky="ew", padx=(0, 8), pady=(0, 4))

    impresoras = obtener_impresoras_sistema()
    combo_impresora = ctk.CTkComboBox(imp_box, values=impresoras if impresoras else ["Ninguna"], font=T.font(10), height=34, corner_radius=8, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
    combo_impresora.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    imp_actual = cfg.get("impresora_ticket", "")
    if imp_actual in impresoras:
        combo_impresora.set(imp_actual)
    elif impresoras:
        combo_impresora.set(impresoras[0])
    else:
        combo_impresora.set("Ninguna")

    def probar_impresora():
        from utils.printer import enviar_impresion_directa
        nombre = combo_impresora.get()
        if not nombre or nombre == "Ninguna":
            messagebox.showwarning("Atención", "Selecciona una impresora primero.", parent=edit_win)
            return
        exito, msg = enviar_impresion_directa(nombre, "=== PRUEBA DE IMPRESORA ===\nRonda Conectado OK\n===========================\n\n")
        if exito:
            messagebox.showinfo("Éxito", f"Prueba enviada a: {nombre}", parent=edit_win)
        else:
            messagebox.showerror("Error", f"No se pudo imprimir:\n{msg}", parent=edit_win)

    ctk.CTkButton(
        imp_box, text="Probar", width=78, height=34, corner_radius=8,
        fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
        border_color=T.BORDER_SUBTLE, border_width=1,
        text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"),
        command=probar_impresora,
    ).pack(side=tk.RIGHT)

    combo_tema = ctk.CTkComboBox(grid, values=["Light", "Dark", "System"], font=T.font(10), height=34, corner_radius=8, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
    combo_tema.grid(row=11, column=1, sticky="ew", padx=(8, 0), pady=(0, 4))
    combo_tema.set(cfg.get("tema", "Light"))

    def cambiar_tema(tema):
        ctk.set_appearance_mode(tema)
        if hasattr(app, "actualizar_estilos_treeview"):
            app.actualizar_estilos_treeview()
        if hasattr(app, "_sincronizar_switch_tema"):
            app._sincronizar_switch_tema()

    combo_tema.configure(command=cambiar_tema)

    def guardar():
        nombre = ent_nombre.get().strip()
        if not nombre:
            messagebox.showwarning("Atención", "El nombre del negocio es obligatorio.", parent=edit_win)
            return
        try:
            propina_pct = float(ent_propina.get() or 10)
        except ValueError:
            propina_pct = 10.0

        impresora = combo_impresora.get()
        if impresora == "Ninguna":
            impresora = ""

        database.guardar_configuracion(
            nombre_empresa=nombre,
            propietario=ent_prop.get().strip(),
            telefono=ent_tel.get().strip(),
            direccion=ent_dir.get().strip(),
            mensaje_ticket=ent_msg.get().strip() or "¡Gracias por su visita!",
            impresora_ticket=impresora,
            pais_operacion=combo_pais.get(),
            supabase_url=cfg.get("supabase_url", ""),
            supabase_key=cfg.get("supabase_key", ""),
            tema=combo_tema.get(),
            whatsapp_dueno=ent_wpp.get().strip(),
            propina_porcentaje=propina_pct,
            tipo_negocio=combo_tipo.get(),
        )
        app.config = database.obtener_configuracion()
        app.actualizar_labels_facturacion()
        if hasattr(app, "actualizar_titulo_ventana"):
            app.actualizar_titulo_ventana()
        edit_win._cerrar_seguro()
        messagebox.showinfo("Éxito", "Configuración actualizada correctamente.")

    ctk.CTkButton(
        footer, text="Cancelar", width=116, height=40, corner_radius=T.RADIUS_CONTROL,
        fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
        border_color=T.BORDER_SUBTLE, border_width=1,
        text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"),
        command=edit_win._cerrar_seguro,
    ).pack(side=tk.LEFT, padx=18, pady=11)

    ctk.CTkButton(
        footer, text="Guardar Cambios", width=190, height=40, corner_radius=T.RADIUS_CONTROL,
        fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(12, "bold"),
        command=guardar,
    ).pack(side=tk.RIGHT, padx=18, pady=11)
