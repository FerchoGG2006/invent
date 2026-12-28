"""
Módulo de Configuración, Login, Registro, Autorización de Administrador y Splash Screen de Ronda.
Identidad visual en obsidiana + dorado cálido, sin términos genéricos de "POS".
"""
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import database
import sys
from utils.sync import probar_conexion_supabase
from utils.branding import APP_NAME, APP_TAGLINE, BRAND_DARK, BRAND_GOLD, BRAND_GOLD_LIGHT, aplicar_icono_ventana, cargar_logo_ctk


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
    """Asegura que la ventana aparezca al frente en Windows 11 aunque root esté oculto."""
    try:
        win.lift()
        win.attributes("-topmost", True)
        win.focus_force()
        win.after(350, lambda: win.attributes("-topmost", False) if win.winfo_exists() else None)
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

    win = ctk.CTkToplevel(app.root)
    win.title(f"{APP_NAME} — Autorización")
    win.geometry("380x315")
    win.configure(fg_color=("#F8FAFC", "#0F172A"))
    win.resizable(False, False)
    win.transient(app.root)
    win.grab_set()
    aplicar_icono_ventana(win)

    win.update_idletasks()
    x = (win.winfo_screenwidth() // 2) - 190
    y = (win.winfo_screenheight() // 2) - 157
    win.geometry(f"+{x}+{y}")

    header = ctk.CTkFrame(win, fg_color="#DC2626", corner_radius=0, height=55)
    header.pack(fill=tk.X)
    ctk.CTkLabel(header, text="🔐 AUTORIZACIÓN REQUERIDA", font=("Segoe UI", 12, "bold"), text_color="#FFFFFF").pack(pady=14)

    ctk.CTkLabel(
        win, text=motivo, font=("Segoe UI", 10, "italic"),
        text_color=("#475569", "#CBD5E1"), wraplength=340, justify=tk.CENTER
    ).pack(pady=(12, 6), padx=15)

    frame_f = ctk.CTkFrame(win, fg_color="transparent")
    frame_f.pack(fill=tk.X, padx=30)

    ctk.CTkLabel(frame_f, text="Usuario Administrador:", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, pady=(4, 1))
    ent_u = ctk.CTkEntry(frame_f, height=32, fg_color=("#FFFFFF", "#1E293B"), text_color=("#0F172A", "#F8FAFC"))
    ent_u.pack(fill=tk.X, pady=(0, 8))
    ent_u.focus_set()

    ctk.CTkLabel(frame_f, text="Contraseña / PIN:", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, pady=(2, 1))
    ent_p = ctk.CTkEntry(frame_f, height=32, show="*", fg_color=("#FFFFFF", "#1E293B"), text_color=("#0F172A", "#F8FAFC"))
    ent_p.pack(fill=tk.X, pady=(0, 14))

    def validar(event=None):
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
        win.destroy()

    ent_u.bind("<Return>", lambda e: ent_p.focus_set())
    ent_p.bind("<Return>", validar)

    btns = ctk.CTkFrame(frame_f, fg_color="transparent")
    btns.pack(fill=tk.X)
    ctk.CTkButton(btns, text="Cancelar", width=110, fg_color="#64748B", hover_color="#475569", text_color="#FFFFFF", command=win.destroy).pack(side=tk.LEFT)
    ctk.CTkButton(btns, text="Autorizar", width=160, fg_color="#10B981", hover_color="#059669", text_color="#FFFFFF", font=("Segoe UI", 10, "bold"), command=validar).pack(side=tk.RIGHT)

    app.root.wait_window(win)
    return resultado["ok"], resultado["admin"]


def mostrar_configuracion_inicial(app):
    """Muestra la ventana de configuración inicial de Ronda."""
    from utils.printer import obtener_impresoras_sistema

    setup_win = ctk.CTkToplevel(app.root)
    setup_win.title(f"Bienvenido a {APP_NAME}")
    setup_win.geometry("510x760")
    setup_win.configure(fg_color=("#F8FAFC", "#0F172A"))
    setup_win.resizable(False, False)
    aplicar_icono_ventana(setup_win)

    setup_win.update_idletasks()
    x = (setup_win.winfo_screenwidth() // 2) - 255
    y = max(20, (setup_win.winfo_screenheight() // 2) - 380)
    setup_win.geometry(f"+{x}+{y}")
    _traer_al_frente(setup_win)

    def on_close():
        app.root.destroy()
        sys.exit(0)
    setup_win.protocol("WM_DELETE_WINDOW", on_close)

    frame_header = ctk.CTkFrame(setup_win, fg_color=BRAND_DARK, corner_radius=0, height=78)
    frame_header.pack(fill=tk.X)
    frame_header.pack_propagate(False)

    hdr_in = ctk.CTkFrame(frame_header, fg_color="transparent")
    hdr_in.pack(expand=True)
    logo_setup = cargar_logo_ctk((44, 44))
    if logo_setup:
        lbl_lg = ctk.CTkLabel(hdr_in, text="", image=logo_setup)
        lbl_lg.image = logo_setup
        lbl_lg.pack(side=tk.LEFT, padx=(0, 12))

    hdr_txt = ctk.CTkFrame(hdr_in, fg_color="transparent")
    hdr_txt.pack(side=tk.LEFT)
    ctk.CTkLabel(hdr_txt, text=APP_NAME.upper(), font=("Segoe UI", 18, "bold"), text_color=BRAND_GOLD_LIGHT).pack(anchor=tk.W)
    ctk.CTkLabel(hdr_txt, text=f"{APP_TAGLINE}  •  Configuración Inicial", font=("Segoe UI", 10), text_color="#94A3B8").pack(anchor=tk.W)

    ctk.CTkLabel(
        setup_win,
        text="Personaliza Ronda con los datos de tu local.\nAparecerán automáticamente en recibos, pre-cuentas y cierres.",
        font=("Segoe UI", 10, "italic"), text_color=("#64748B", "#94A3B8"), justify=tk.CENTER
    ).pack(pady=8)

    frame_form = ctk.CTkScrollableFrame(setup_win, fg_color=("#FFFFFF", "#1E293B"), border_color=("#E2E8F0", "#334155"), border_width=1, corner_radius=12)
    frame_form.pack(fill=tk.BOTH, expand=True, padx=22, pady=(0, 16))

    campos = [
        ("Nombre del Negocio *", "nombre", ""),
        ("Propietario", "propietario", ""),
        ("Teléfono del Local", "telefono", ""),
        ("Dirección del Local", "direccion", ""),
        ("WhatsApp del Dueño (para cierres de caja)", "whatsapp_dueno", ""),
        ("Propina Sugerida en Mesas (%)", "propina_pct", "10"),
        ("Mensaje del Comprobante", "mensaje", "¡Gracias por su visita!"),
    ]

    entries = {}
    for label_text, key, default_val in campos:
        ctk.CTkLabel(frame_form, text=label_text, font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(6, 1))
        entry = ctk.CTkEntry(frame_form, font=("Segoe UI", 10), fg_color=("#F8FAFC", "#0F172A"), text_color=("#0F172A", "#F8FAFC"), border_color=("#D1D5DB", "#475569"), height=32, corner_radius=6)
        entry.pack(fill=tk.X, padx=15, pady=1)
        if default_val:
            entry.insert(0, default_val)
        entries[key] = entry

    ctk.CTkLabel(frame_form, text="Tipo de Negocio", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(6, 1))
    combo_tipo = ctk.CTkComboBox(frame_form, values=TIPOS_NEGOCIO, font=("Segoe UI", 10), height=32, corner_radius=6)
    combo_tipo.pack(fill=tk.X, padx=15, pady=1)
    combo_tipo.set("Estanco / Resto-bar")

    ctk.CTkLabel(frame_form, text="Impresora Térmica (Opcional)", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(6, 1))
    impresoras = obtener_impresoras_sistema()
    combo_impresora = ctk.CTkComboBox(frame_form, values=impresoras if impresoras else ["Ninguna"], font=("Segoe UI", 10), height=32, corner_radius=6)
    combo_impresora.pack(fill=tk.X, padx=15, pady=1)
    combo_impresora.set(impresoras[0] if impresoras else "Ninguna")

    ctk.CTkLabel(frame_form, text="País / Régimen", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(6, 1))
    combo_pais = ctk.CTkComboBox(frame_form, values=PAISES_OPERACION, font=("Segoe UI", 10), height=32, corner_radius=6)
    combo_pais.pack(fill=tk.X, padx=15, pady=1)
    combo_pais.set("Colombia")

    chk_plantilla = ctk.CTkCheckBox(
        frame_form,
        text="🍻 Cargar catálogo base Estanco / Resto-bar (Cervezas, Licores, Combos)",
        font=("Segoe UI", 10, "bold"),
        text_color=("#0F172A", "#F8FAFC"),
    )
    chk_plantilla.pack(anchor=tk.W, padx=15, pady=(12, 6))
    chk_plantilla.select()

    switch_nube = ctk.CTkSwitch(
        frame_form, text="☁️ Sincronizar con Panel Web propio (Supabase)",
        font=("Segoe UI", 10, "bold"), text_color=("#0F172A", "#F8FAFC"), progress_color=BRAND_GOLD
    )
    switch_nube.pack(anchor=tk.W, padx=15, pady=(8, 4))

    frame_nube = ctk.CTkFrame(frame_form, fg_color="transparent")
    ctk.CTkLabel(frame_nube, text="Supabase URL:", font=("Segoe UI", 9, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
    ent_sb_url = ctk.CTkEntry(frame_nube, placeholder_text="https://tu-proyecto.supabase.co", height=28)
    ent_sb_url.pack(fill=tk.X, pady=(0, 4))
    ctk.CTkLabel(frame_nube, text="Supabase Anon/Publishable Key:", font=("Segoe UI", 9, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
    ent_sb_key = ctk.CTkEntry(frame_nube, placeholder_text="sb_publishable_...", height=28)
    ent_sb_key.pack(fill=tk.X)

    def toggle_nube():
        if switch_nube.get() == 1:
            frame_nube.pack(fill=tk.X, padx=15, pady=(0, 8))
        else:
            frame_nube.pack_forget()

    switch_nube.configure(command=toggle_nube)

    def guardar():
        nombre = entries["nombre"].get().strip()
        if not nombre:
            messagebox.showwarning("Atención", "El nombre del negocio es obligatorio.", parent=setup_win)
            return
        try:
            propina_pct = float(entries["propina_pct"].get() or 10)
        except ValueError:
            propina_pct = 10.0

        impresora = combo_impresora.get()
        if impresora == "Ninguna":
            impresora = ""

        sb_url = ent_sb_url.get().strip() if switch_nube.get() == 1 else ""
        sb_key = ent_sb_key.get().strip() if switch_nube.get() == 1 else ""
        if sb_url and sb_key:
            exito_sb, _msg_sb = probar_conexion_supabase(sb_url, sb_key)
            if not exito_sb:
                if not messagebox.askyesno("Error en la nube", "No se pudo conectar a Supabase. ¿Guardar de todas formas?", parent=setup_win):
                    return

        database.guardar_configuracion(
            nombre_empresa=nombre,
            propietario=entries["propietario"].get().strip(),
            telefono=entries["telefono"].get().strip(),
            direccion=entries["direccion"].get().strip(),
            mensaje_ticket=entries["mensaje"].get().strip() or "¡Gracias por su visita!",
            impresora_ticket=impresora,
            pais_operacion=combo_pais.get(),
            supabase_url=sb_url,
            supabase_key=sb_key,
            tema="Dark",  # Modo oscuro por defecto, ideal para estancos y bares
            whatsapp_dueno=entries["whatsapp_dueno"].get().strip(),
            propina_porcentaje=propina_pct,
            tipo_negocio=combo_tipo.get(),
        )

        if chk_plantilla.get() == 1:
            database.cargar_plantilla_estanco_bar()

        ctk.set_appearance_mode("Dark")
        app.config = database.obtener_configuracion()
        app.actualizar_estilos_treeview()
        app.actualizar_titulo_ventana()
        app.cargar_datos()
        setup_win.destroy()
        mostrar_registro_administrador(app)

    ctk.CTkButton(
        frame_form, text="Continuar →", font=("Segoe UI", 11, "bold"),
        fg_color="#D97706", hover_color="#B45309", text_color="#FFFFFF", height=40, corner_radius=8, command=guardar
    ).pack(fill=tk.X, padx=15, pady=18)


def mostrar_registro_administrador(app):
    """Muestra la ventana de registro del primer usuario administrador."""
    reg_win = ctk.CTkToplevel(app.root)
    reg_win.title(f"{APP_NAME} — Crear Administrador")
    reg_win.geometry("420x490")
    reg_win.configure(fg_color=("#F8FAFC", "#0F172A"))
    reg_win.resizable(False, False)
    aplicar_icono_ventana(reg_win)

    reg_win.update_idletasks()
    x = (reg_win.winfo_screenwidth() // 2) - 210
    y = (reg_win.winfo_screenheight() // 2) - 245
    reg_win.geometry(f"+{x}+{y}")
    _traer_al_frente(reg_win)

    def on_close():
        app.root.destroy()
        sys.exit(0)
    reg_win.protocol("WM_DELETE_WINDOW", on_close)

    frame_header = ctk.CTkFrame(reg_win, fg_color=BRAND_DARK, corner_radius=0, height=64)
    frame_header.pack(fill=tk.X)
    ctk.CTkLabel(frame_header, text="CREAR CUENTA DE ADMINISTRADOR", font=("Segoe UI", 12, "bold"), text_color=BRAND_GOLD_LIGHT).pack(pady=18)

    logo_reg = cargar_logo_ctk((68, 68))
    if logo_reg:
        lbl_l = ctk.CTkLabel(reg_win, text="", image=logo_reg)
        lbl_l.image = logo_reg
        lbl_l.pack(pady=(16, 8))

    frame_form = ctk.CTkFrame(reg_win, fg_color=("#FFFFFF", "#1E293B"), border_color=("#E2E8F0", "#334155"), border_width=1, corner_radius=12)
    frame_form.pack(fill=tk.BOTH, expand=True, padx=36, pady=(6, 26))

    ctk.CTkLabel(frame_form, text="Nombre de Usuario *", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=24, pady=(18, 2))
    entry_user = ctk.CTkEntry(frame_form, font=("Segoe UI", 10), fg_color=("#F8FAFC", "#0F172A"), text_color=("#0F172A", "#F8FAFC"), border_color=("#D1D5DB", "#475569"), height=36, corner_radius=6)
    entry_user.pack(fill=tk.X, padx=24, pady=2)
    entry_user.focus_set()

    ctk.CTkLabel(frame_form, text="Contraseña / PIN *", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=24, pady=(14, 2))
    entry_pass = ctk.CTkEntry(frame_form, font=("Segoe UI", 10), fg_color=("#F8FAFC", "#0F172A"), text_color=("#0F172A", "#F8FAFC"), border_color=("#D1D5DB", "#475569"), height=36, corner_radius=6, show="*")
    entry_pass.pack(fill=tk.X, padx=24, pady=2)

    def guardar_usuario(event=None):
        user = entry_user.get().strip()
        password = entry_pass.get().strip()
        if not user:
            messagebox.showwarning("Usuario inválido", "El nombre de usuario no puede estar vacío.", parent=reg_win)
            return
        if not password or len(password) < 4:
            messagebox.showwarning("Contraseña inválida", "La contraseña debe tener al menos 4 caracteres.", parent=reg_win)
            return

        if database.crear_usuario(user, password, "Administrador", nombre=user):
            reg_win.destroy()
            mostrar_login(app)
        else:
            messagebox.showerror("Error", "No se pudo registrar el usuario. Ya existe.", parent=reg_win)

    entry_user.bind("<Return>", lambda e: entry_pass.focus_set())
    entry_pass.bind("<Return>", guardar_usuario)

    ctk.CTkButton(
        frame_form, text="Crear Cuenta y Entrar", font=("Segoe UI", 11, "bold"),
        fg_color="#D97706", hover_color="#B45309", text_color="#FFFFFF", height=40, corner_radius=8, command=guardar_usuario
    ).pack(fill=tk.X, padx=24, pady=24)


def mostrar_login(app):
    """Muestra la ventana de inicio de sesión con marca Ronda."""
    login_win = ctk.CTkToplevel(app.root)
    login_win.title(f"{APP_NAME} — Iniciar Sesión")
    login_win.geometry("420x520")
    login_win.configure(fg_color=("#F8FAFC", "#0F172A"))
    login_win.resizable(False, False)
    aplicar_icono_ventana(login_win)

    login_win.update_idletasks()
    x = (login_win.winfo_screenwidth() // 2) - 210
    y = (login_win.winfo_screenheight() // 2) - 260
    login_win.geometry(f"+{x}+{y}")
    _traer_al_frente(login_win)

    def on_close():
        app.root.destroy()
        sys.exit(0)
    login_win.protocol("WM_DELETE_WINDOW", on_close)

    frame_header = ctk.CTkFrame(login_win, fg_color=BRAND_DARK, corner_radius=0, height=74)
    frame_header.pack(fill=tk.X)
    frame_header.pack_propagate(False)

    nombre_empresa = app.config["nombre_empresa"].upper() if app.config else APP_NAME.upper()
    ctk.CTkLabel(frame_header, text=nombre_empresa, font=("Segoe UI", 13, "bold"), text_color="#FFFFFF").pack(pady=(14, 1))
    ctk.CTkLabel(frame_header, text=f"{APP_NAME.upper()}  •  {APP_TAGLINE.upper()}", font=("Segoe UI", 9, "bold"), text_color=BRAND_GOLD_LIGHT).pack(pady=(0, 10))

    logo_login = cargar_logo_ctk((78, 78))
    if logo_login:
        lbl_lg = ctk.CTkLabel(login_win, text="", image=logo_login)
        lbl_lg.image = logo_login
        lbl_lg.pack(pady=(16, 10))

    frame_form = ctk.CTkFrame(login_win, fg_color=("#FFFFFF", "#1E293B"), border_color=("#E2E8F0", "#334155"), border_width=1, corner_radius=12)
    frame_form.pack(fill=tk.BOTH, expand=True, padx=36, pady=(4, 26))

    ctk.CTkLabel(frame_form, text="Usuario *", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=24, pady=(18, 2))
    entry_user = ctk.CTkEntry(frame_form, font=("Segoe UI", 10), fg_color=("#F8FAFC", "#0F172A"), text_color=("#0F172A", "#F8FAFC"), border_color=("#D1D5DB", "#475569"), height=36, corner_radius=6)
    entry_user.pack(fill=tk.X, padx=24, pady=2)
    entry_user.focus_set()

    ctk.CTkLabel(frame_form, text="Contraseña *", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=24, pady=(12, 2))
    entry_pass = ctk.CTkEntry(frame_form, font=("Segoe UI", 10), fg_color=("#F8FAFC", "#0F172A"), text_color=("#0F172A", "#F8FAFC"), border_color=("#D1D5DB", "#475569"), height=36, corner_radius=6, show="*")
    entry_pass.pack(fill=tk.X, padx=24, pady=2)

    def intentar_login(event=None):
        user = entry_user.get().strip()
        password = entry_pass.get().strip()
        if not user or not password:
            messagebox.showwarning("Atención", "Por favor ingresa usuario y contraseña.", parent=login_win)
            return

        usuario_autenticado = database.verificar_usuario(user, password)
        if usuario_autenticado:
            app.current_user = usuario_autenticado
            app.usuario_actual_id = usuario_autenticado["id"]
            login_win.destroy()
            app.root.deiconify()
            _traer_al_frente(app.root)
            if hasattr(app, "aplicar_permisos_rol"):
                app.aplicar_permisos_rol()
        else:
            messagebox.showerror("Error de acceso", "Usuario o contraseña incorrectos.", parent=login_win)
            entry_pass.delete(0, tk.END)
            entry_pass.focus_set()

    entry_user.bind("<Return>", lambda e: entry_pass.focus_set())
    entry_pass.bind("<Return>", intentar_login)

    ctk.CTkButton(
        frame_form, text="Iniciar Sesión", font=("Segoe UI", 11, "bold"),
        fg_color="#D97706", hover_color="#B45309", text_color="#FFFFFF", height=40, corner_radius=8, command=intentar_login
    ).pack(fill=tk.X, padx=24, pady=24)


def cerrar_sesion(app):
    """Cierra la sesión actual y muestra la pantalla de login."""
    if messagebox.askyesno("Cerrar Sesión", "¿Estás seguro de que deseas cerrar sesión?"):
        app.root.withdraw()
        app.current_user = None
        app.usuario_actual_id = None
        mostrar_login(app)


def mostrar_editar_configuracion(app):
    """Muestra la ventana de edición de la configuración del negocio (solo Administrador)."""
    ok_admin, _ = solicitar_autorizacion_admin(app, "Modificar la configuración del negocio requiere permisos de Administrador.")
    if not ok_admin:
        return

    from utils.printer import obtener_impresoras_sistema

    edit_win = ctk.CTkToplevel(app.root)
    edit_win.title(f"{APP_NAME} — Configuración del Negocio")
    edit_win.geometry("500x760")
    edit_win.configure(fg_color=("#F8FAFC", "#0F172A"))
    edit_win.resizable(False, False)
    edit_win.grab_set()
    aplicar_icono_ventana(edit_win)

    edit_win.update_idletasks()
    x = (edit_win.winfo_screenwidth() // 2) - 250
    y = max(20, (edit_win.winfo_screenheight() // 2) - 380)
    edit_win.geometry(f"+{x}+{y}")

    frame_header = ctk.CTkFrame(edit_win, fg_color=BRAND_DARK, corner_radius=0, height=64)
    frame_header.pack(fill=tk.X)
    ctk.CTkLabel(frame_header, text=f"⚙️  {APP_NAME.upper()} — CONFIGURACIÓN", font=("Segoe UI", 13, "bold"), text_color=BRAND_GOLD_LIGHT).pack(pady=18)

    frame_form = ctk.CTkScrollableFrame(edit_win, fg_color=("#FFFFFF", "#1E293B"), border_color=("#E2E8F0", "#334155"), border_width=1, corner_radius=12)
    frame_form.pack(fill=tk.BOTH, expand=True, padx=22, pady=14)

    cfg = app.config or {}
    campos = [
        ("Nombre del Negocio *", "nombre", cfg.get("nombre_empresa", "")),
        ("Propietario", "propietario", cfg.get("propietario", "")),
        ("Teléfono del Local", "telefono", cfg.get("telefono", "")),
        ("Dirección del Local", "direccion", cfg.get("direccion", "")),
        ("WhatsApp del Dueño (para cierres de turno)", "whatsapp_dueno", cfg.get("whatsapp_dueno", "")),
        ("Propina Sugerida (%)", "propina_pct", str(int(cfg.get("propina_porcentaje", 10)))),
        ("Mensaje del Comprobante", "mensaje", cfg.get("mensaje_ticket", "¡Gracias por su visita!")),
    ]

    entries = {}
    for label_text, key, default_val in campos:
        ctk.CTkLabel(frame_form, text=label_text, font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(6, 1))
        entry = ctk.CTkEntry(frame_form, font=("Segoe UI", 10), fg_color=("#F8FAFC", "#0F172A"), text_color=("#0F172A", "#F8FAFC"), border_color=("#D1D5DB", "#475569"), height=32, corner_radius=6)
        entry.pack(fill=tk.X, padx=15, pady=1)
        entry.insert(0, default_val)
        entries[key] = entry

    ctk.CTkLabel(frame_form, text="Tipo de Negocio", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(6, 1))
    combo_tipo = ctk.CTkComboBox(frame_form, values=TIPOS_NEGOCIO, font=("Segoe UI", 10), height=32, corner_radius=6)
    combo_tipo.pack(fill=tk.X, padx=15, pady=1)
    combo_tipo.set(cfg.get("tipo_negocio", "Estanco / Resto-bar"))

    ctk.CTkLabel(frame_form, text="Impresora Térmica", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(6, 1))
    impresoras = obtener_impresoras_sistema()
    combo_impresora = ctk.CTkComboBox(frame_form, values=impresoras if impresoras else ["Ninguna"], font=("Segoe UI", 10), height=32, corner_radius=6)
    combo_impresora.pack(fill=tk.X, padx=15, pady=1)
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

    ctk.CTkButton(frame_form, text="🖨️ Probar Impresora", font=("Segoe UI", 10, "bold"), fg_color=("#E2E8F0", "#334155"), hover_color=("#CBD5E1", "#475569"), text_color=("#0F172A", "#F8FAFC"), height=30, corner_radius=6, command=probar_impresora).pack(fill=tk.X, padx=15, pady=6)

    ctk.CTkLabel(frame_form, text="País / Régimen", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(6, 1))
    combo_pais = ctk.CTkComboBox(frame_form, values=PAISES_OPERACION, font=("Segoe UI", 10), height=32, corner_radius=6)
    combo_pais.pack(fill=tk.X, padx=15, pady=1)
    pais_actual = cfg.get("pais_operacion", "Colombia")
    combo_pais.set(pais_actual if pais_actual in PAISES_OPERACION else "Colombia")

    ctk.CTkLabel(frame_form, text="Tema Visual (Modo Oscuro recomendado para bares)", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W, padx=15, pady=(8, 1))
    combo_tema = ctk.CTkComboBox(frame_form, values=["Dark", "Light", "System"], font=("Segoe UI", 10), height=32, corner_radius=6)
    combo_tema.pack(fill=tk.X, padx=15, pady=1)
    combo_tema.set(cfg.get("tema", "Dark"))

    def cambiar_tema(tema):
        ctk.set_appearance_mode(tema)
        if hasattr(app, "actualizar_estilos_treeview"):
            app.actualizar_estilos_treeview()

    combo_tema.configure(command=cambiar_tema)

    switch_nube = ctk.CTkSwitch(
        frame_form, text="☁️ Sincronización con Panel Web propio (Supabase)",
        font=("Segoe UI", 10, "bold"), text_color=("#0F172A", "#F8FAFC"), progress_color=BRAND_GOLD
    )
    switch_nube.pack(anchor=tk.W, padx=15, pady=(12, 4))

    frame_nube = ctk.CTkFrame(frame_form, fg_color="transparent")
    ctk.CTkLabel(frame_nube, text="Supabase URL:", font=("Segoe UI", 9, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
    ent_sb_url = ctk.CTkEntry(frame_nube, placeholder_text="https://tu-proyecto.supabase.co", height=28)
    ent_sb_url.pack(fill=tk.X, pady=(0, 4))
    ent_sb_url.insert(0, cfg.get("supabase_url", ""))

    ctk.CTkLabel(frame_nube, text="Supabase Anon/Publishable Key:", font=("Segoe UI", 9, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
    ent_sb_key = ctk.CTkEntry(frame_nube, placeholder_text="sb_publishable_...", height=28)
    ent_sb_key.pack(fill=tk.X, pady=(0, 6))
    ent_sb_key.insert(0, cfg.get("supabase_key", ""))

    def probar_nube():
        url = ent_sb_url.get().strip()
        key = ent_sb_key.get().strip()
        if not url or not key:
            messagebox.showwarning("Atención", "Ingresa la URL y Key de Supabase primero.", parent=edit_win)
            return
        exito_sb, msg_sb = probar_conexion_supabase(url, key)
        if exito_sb:
            messagebox.showinfo("Conexión en la Nube", "Conexión a Supabase exitosa.", parent=edit_win)
        else:
            messagebox.showerror("Error en la Nube", msg_sb, parent=edit_win)

    ctk.CTkButton(frame_nube, text="☁️ Probar Conexión Supabase", height=28, fg_color=("#E2E8F0", "#334155"), text_color=("#0F172A", "#F8FAFC"), command=probar_nube).pack(fill=tk.X)

    def toggle_nube():
        if switch_nube.get() == 1:
            frame_nube.pack(fill=tk.X, padx=15, pady=(0, 8))
        else:
            frame_nube.pack_forget()

    switch_nube.configure(command=toggle_nube)
    if cfg.get("supabase_url"):
        switch_nube.select()
        frame_nube.pack(fill=tk.X, padx=15, pady=(0, 8))

    def guardar():
        nombre = entries["nombre"].get().strip()
        if not nombre:
            messagebox.showwarning("Atención", "El nombre del negocio es obligatorio.", parent=edit_win)
            return
        try:
            propina_pct = float(entries["propina_pct"].get() or 10)
        except ValueError:
            propina_pct = 10.0

        impresora = combo_impresora.get()
        if impresora == "Ninguna":
            impresora = ""

        sb_url = ent_sb_url.get().strip() if switch_nube.get() == 1 else ""
        sb_key = ent_sb_key.get().strip() if switch_nube.get() == 1 else ""

        database.guardar_configuracion(
            nombre_empresa=nombre,
            propietario=entries["propietario"].get().strip(),
            telefono=entries["telefono"].get().strip(),
            direccion=entries["direccion"].get().strip(),
            mensaje_ticket=entries["mensaje"].get().strip() or "¡Gracias por su visita!",
            impresora_ticket=impresora,
            pais_operacion=combo_pais.get(),
            supabase_url=sb_url,
            supabase_key=sb_key,
            tema=combo_tema.get(),
            whatsapp_dueno=entries["whatsapp_dueno"].get().strip(),
            propina_porcentaje=propina_pct,
            tipo_negocio=combo_tipo.get(),
        )
        app.config = database.obtener_configuracion()
        app.actualizar_labels_facturacion()
        if hasattr(app, "actualizar_titulo_ventana"):
            app.actualizar_titulo_ventana()
        edit_win.destroy()
        messagebox.showinfo("Éxito", "Configuración actualizada correctamente.")

    ctk.CTkButton(
        frame_form, text="Guardar Cambios", font=("Segoe UI", 11, "bold"),
        fg_color="#10B981", hover_color="#059669", text_color="#FFFFFF", height=40, corner_radius=8, command=guardar
    ).pack(fill=tk.X, padx=15, pady=(14, 6))

    ctk.CTkButton(
        frame_form, text="⚠️ Vaciar Sistema (Limpiar Datos de Prueba)", font=("Segoe UI", 10, "bold"),
        fg_color="#EF4444", hover_color="#DC2626", text_color="#FFFFFF", height=34, corner_radius=8,
        command=lambda: (edit_win.destroy(), app.reiniciar_sistema())
    ).pack(fill=tk.X, padx=15, pady=(4, 16))


def mostrar_splash(app, config):
    """Muestra la pantalla de carga oficial de Ronda con logo y barra dorada."""
    app.root.withdraw()

    splash = ctk.CTkToplevel(app.root)
    splash.overrideredirect(True)
    splash.configure(fg_color=BRAND_DARK)

    width, height = 500, 340
    x = (splash.winfo_screenwidth() // 2) - (width // 2)
    y = (splash.winfo_screenheight() // 2) - (height // 2)
    splash.geometry(f"{width}x{height}+{x}+{y}")
    splash.attributes("-topmost", True)
    splash.lift()

    frame_content = ctk.CTkFrame(splash, fg_color=BRAND_DARK, corner_radius=0)
    frame_content.pack(expand=True, fill=tk.BOTH, padx=32, pady=24)

    logo_splash = cargar_logo_ctk((92, 92))
    if logo_splash:
        lbl_lg = ctk.CTkLabel(frame_content, text="", image=logo_splash)
        lbl_lg.image = logo_splash
        lbl_lg.pack(pady=(6, 8))

    ctk.CTkLabel(frame_content, text=APP_NAME.upper(), font=("Segoe UI", 22, "bold"), text_color=BRAND_GOLD_LIGHT).pack()
    ctk.CTkLabel(frame_content, text=APP_TAGLINE.upper(), font=("Segoe UI", 9, "bold"), text_color="#94A3B8").pack(pady=(0, 8))

    divider = ctk.CTkFrame(frame_content, fg_color="#27272A", height=1, corner_radius=0)
    divider.pack(fill=tk.X, pady=8)

    ctk.CTkLabel(frame_content, text=config["nombre_empresa"].upper(), font=("Segoe UI", 14, "bold"), text_color="#FFFFFF", wraplength=430).pack(pady=(4, 4))
    ctk.CTkLabel(frame_content, text="Cargando mesas, caja e inventario...", font=("Segoe UI", 10, "italic"), text_color="#64748B").pack(pady=(2, 8))

    loader_bg = ctk.CTkFrame(frame_content, fg_color="#27272A", height=4, corner_radius=2)
    loader_bg.pack(fill=tk.X, pady=(6, 0))
    loader_fg = ctk.CTkFrame(loader_bg, fg_color=BRAND_GOLD, height=4, width=1, corner_radius=2)
    loader_fg.pack(side=tk.LEFT)

    def animate(w):
        if w < 436 and splash.winfo_exists():
            loader_fg.configure(width=w)
            splash.after(12, lambda: animate(w + 7))

    animate(1)

    def cerrar_splash():
        if splash.winfo_exists():
            splash.destroy()
        mostrar_login(app)

    app.root.after(1300, cerrar_splash)
