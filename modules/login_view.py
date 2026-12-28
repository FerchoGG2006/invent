"""
Pantalla de inicio de sesión comercial estilo minimalista claro para Ronda.
Se monta directamente dentro de la ventana principal (sin popups que se corten)
y mantiene totalmente oculto el Panel Maestro del Creador (5 clics al logo o Ctrl+Shift+R).
"""
import time
import tkinter as tk
from tkinter import messagebox
import webbrowser
import customtkinter as ctk

import database
from utils import licensing
from utils import theme as T
from utils.branding import APP_NAME, APP_TAGLINE, cargar_logo_ctk
from utils.ui_components import crear_dialogo
from utils.updater import APP_VERSION


# Alias sobre tokens.json de Ronda (soporte nativo Día y Noche con contraste WCAG 2.1)
BG_CANVAS = T.CANVAS_BG
CARD_BG = T.SURFACE_BG
CARD_BORDER = T.BORDER_SUBTLE
INPUT_BG = T.SURFACE_SUBTLE
INPUT_BORDER = T.BORDER_STRONG
TEXT_PRIMARY = T.TEXT_PRIMARY
TEXT_SECONDARY = T.TEXT_SECONDARY
TEXT_MUTED = T.TEXT_MUTED
TEXT_FOOTER = T.TEXT_MUTED
ACCENT_GOLD = T.PRIMARY_BG
ACCENT_GOLD_HOVER = T.PRIMARY_HOVER
ACCENT_ON_GOLD = T.PRIMARY_TEXT


class LoginView(ctk.CTkFrame):
    """Vista principal de acceso al sistema (centrada, limpia y adaptada a Día y Noche)."""

    SECRET_LOGO_CLICKS = 5
    SECRET_CLICK_WINDOW_SEC = 2.6

    def __init__(self, master, app, on_login_success):
        super().__init__(master, fg_color=BG_CANVAS, corner_radius=0)
        self.app = app
        self.on_login_success = on_login_success
        self._password_visible = False
        self._logo_taps = 0
        self._last_logo_tap = 0.0

        self._build_ui()
        self.refresh()

    def _build_ui(self):
        # Contenedor central siempre alineado al centro de la ventana
        self.wrapper = ctk.CTkFrame(self, fg_color="transparent", width=408)
        self.wrapper.place(relx=0.5, rely=0.5, anchor="center")

        # --- ENCABEZADO DE MARCA ---
        header = ctk.CTkFrame(self.wrapper, fg_color="transparent")
        header.pack(fill=tk.X, pady=(0, 12))

        self._logo_img = cargar_logo_ctk((64, 64))
        if self._logo_img:
            self.lbl_logo = ctk.CTkLabel(header, text="", image=self._logo_img)
            self.lbl_logo.pack(pady=(0, 6))
            self.lbl_logo.bind("<Button-1>", self._on_logo_click)

        self.lbl_wordmark = ctk.CTkLabel(
            header,
            text=APP_NAME.upper(),
            font=T.font(22, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.lbl_wordmark.pack()
        self.lbl_wordmark.bind("<Button-1>", self._on_logo_click)

        ctk.CTkLabel(
            header,
            text=f"Sistema de Control para {APP_TAGLINE}",
            font=T.font(11, "bold"),
            text_color=TEXT_MUTED,
        ).pack(pady=(1, 6))

        # Badge del local activo / estado de licencia
        self.badge_frame = ctk.CTkFrame(
            header,
            fg_color=T.WARNING_SOFT_BG,
            border_color=T.WARNING_SOFT_BORDER,
            border_width=1,
            corner_radius=14,
        )
        self.lbl_badge = ctk.CTkLabel(
            self.badge_frame,
            text="",
            font=T.font(10, "bold"),
            text_color=T.WARNING_TEXT,
        )
        self.lbl_badge.pack(padx=12, pady=3)

        # --- TARJETA DE ACCESO ---
        self.card = ctk.CTkFrame(
            self.wrapper,
            fg_color=CARD_BG,
            border_color=CARD_BORDER,
            border_width=1,
            corner_radius=T.RADIUS_PANEL,
            width=400,
        )
        self.card.pack(fill=tk.X)

        card_inner = ctk.CTkFrame(self.card, fg_color="transparent", width=356)
        card_inner.pack(fill=tk.BOTH, expand=True, padx=22, pady=20)

        # Banners inline (ocultos hasta necesitarlos)
        self.banner_success = ctk.CTkFrame(
            card_inner,
            fg_color=T.SUCCESS_SOFT_BG,
            border_color=T.SUCCESS_SOFT_BORDER,
            border_width=1,
            corner_radius=T.RADIUS_CONTROL,
        )
        self.lbl_success = ctk.CTkLabel(
            self.banner_success,
            text="",
            font=T.font(10, "bold"),
            text_color=T.SUCCESS_TEXT,
            wraplength=332,
            justify=tk.LEFT,
        )
        self.lbl_success.pack(anchor=tk.W, padx=10, pady=7)

        self.banner_error = ctk.CTkFrame(
            card_inner,
            fg_color=T.DANGER_SOFT_BG,
            border_color=T.DANGER_SOFT_BORDER,
            border_width=1,
            corner_radius=T.RADIUS_CONTROL,
        )
        self.lbl_error = ctk.CTkLabel(
            self.banner_error,
            text="",
            font=T.font(10, "bold"),
            text_color=T.DANGER_TEXT,
            wraplength=332,
            justify=tk.LEFT,
        )
        self.lbl_error.pack(anchor=tk.W, padx=10, pady=7)

        # Campo Usuario
        self.lbl_user_title = ctk.CTkLabel(
            card_inner,
            text="Usuario",
            font=T.font(11, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.lbl_user_title.pack(anchor=tk.W, pady=(2, 4))

        self.entry_user = ctk.CTkEntry(
            card_inner,
            placeholder_text="Ingresa tu usuario",
            placeholder_text_color=TEXT_MUTED,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            border_width=1,
            text_color=TEXT_PRIMARY,
            font=T.font(12),
            height=42,
            corner_radius=T.RADIUS_CONTROL,
            width=356,
        )
        self.entry_user.pack(fill=tk.X, pady=(0, 12))

        # Campo Contraseña con botón Ver/Ocultar integrado
        ctk.CTkLabel(
            card_inner,
            text="Contraseña",
            font=T.font(11, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor=tk.W, pady=(0, 4))

        self.pass_box = ctk.CTkFrame(
            card_inner,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            border_width=1,
            corner_radius=T.RADIUS_CONTROL,
            height=42,
        )
        self.pass_box.pack(fill=tk.X, pady=(0, 10))
        self.pass_box.pack_propagate(False)

        self.entry_pass = ctk.CTkEntry(
            self.pass_box,
            placeholder_text="Ingresa tu contraseña",
            placeholder_text_color=TEXT_MUTED,
            fg_color="transparent",
            border_width=0,
            text_color=TEXT_PRIMARY,
            font=T.font(12),
            show="•",
        )
        self.entry_pass.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0), pady=2)

        self.btn_toggle_pass = ctk.CTkButton(
            self.pass_box,
            text="Ver",
            width=60,
            height=30,
            corner_radius=8,
            fg_color="transparent",
            hover_color=T.NEUTRAL_HOVER,
            text_color=TEXT_SECONDARY,
            font=T.font(10, "bold"),
            command=self._toggle_password,
        )
        self.btn_toggle_pass.pack(side=tk.RIGHT, padx=(0, 5), pady=5)

        # Recordar credenciales
        self.var_remember = tk.BooleanVar(value=True)
        self.chk_remember = ctk.CTkCheckBox(
            card_inner,
            text="Recordar credenciales en este equipo",
            variable=self.var_remember,
            font=T.font(10, "bold"),
            text_color=TEXT_SECONDARY,
            fg_color=ACCENT_GOLD,
            hover_color=ACCENT_GOLD_HOVER,
            border_color=INPUT_BORDER,
            checkmark_color=ACCENT_ON_GOLD,
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        )
        self.chk_remember.pack(anchor=tk.W, pady=(2, 14))

        # Botón principal Ingresar (Oro marca + Carbón onGold -> 10.1:1 WCAG AAA)
        self.btn_login = ctk.CTkButton(
            card_inner,
            text="Ingresar",
            font=T.font(13, "bold"),
            fg_color=ACCENT_GOLD,
            hover_color=ACCENT_GOLD_HOVER,
            text_color=ACCENT_ON_GOLD,
            height=T.HEIGHT_BUTTON,
            corner_radius=T.RADIUS_CONTROL,
            command=self._do_login,
        )
        self.btn_login.pack(fill=tk.X)

        self.entry_user.bind("<Return>", lambda _e: self.entry_pass.focus_set())
        self.entry_pass.bind("<Return>", lambda _e: self._do_login())

        # --- ENLACES SECUNDARIOS DISCRETOS (SIN BOTÓN DE DISTRIBUIDOR VISIBLE) ---
        links = ctk.CTkFrame(self.wrapper, fg_color="transparent")
        links.pack(fill=tk.X, pady=(12, 6))

        ctk.CTkButton(
            links,
            text="¿Olvidaste tu contraseña?",
            fg_color="transparent",
            hover_color=T.SURFACE_SUBTLE,
            text_color=TEXT_SECONDARY,
            font=T.font(10, "bold"),
            height=26,
            corner_radius=6,
            command=self._mostrar_ayuda_clave,
        ).pack(pady=1)

        self.btn_activate_link = ctk.CTkButton(
            links,
            text="¿Tienes un código de activación? Activar local",
            fg_color="transparent",
            hover_color=T.SELECTED_BG,
            text_color=T.WARNING_TEXT,
            font=T.font(10, "bold"),
            height=26,
            corner_radius=6,
            command=self._abrir_modal_activacion,
        )
        self.btn_activate_link.pack(pady=1)

        ctk.CTkButton(
            links,
            text="¿Quieres Ronda para tu estanco o bar? Solicitar acceso",
            fg_color="transparent",
            hover_color=T.SURFACE_SUBTLE,
            text_color=T.SUCCESS_TEXT,
            font=T.font(10, "bold"),
            height=26,
            corner_radius=6,
            command=self._solicitar_acceso_whatsapp,
        ).pack(pady=1)

        # Pie de versión discreto
        ctk.CTkLabel(
            self.wrapper,
            text=f"{APP_NAME} Desktop v{APP_VERSION}",
            font=T.font(9),
            text_color=TEXT_FOOTER,
        ).pack(pady=(6, 0))

    # ==========================================
    # ESTADO DINÁMICO Y MENSAJES INLINE
    # ==========================================

    def refresh(self, preserve_banner=False):
        """Recarga nombre del local, estado de licencia y credenciales recordadas."""
        if not preserve_banner:
            self._clear_banners()

        self.app.config = database.obtener_configuracion()
        lic = licensing.obtener_estado_licencia()
        cfg = self.app.config

        estado = lic["estado"]
        nombre_local = cfg["nombre_empresa"] if cfg and cfg.get("nombre_empresa") else ""

        if estado in ("ACTIVA", "PRUEBA") and nombre_local:
            plan_txt = lic["plan"] or "Comercial"
            if lic["dias_restantes"] is not None and lic["dias_restantes"] <= 5:
                texto_badge = f"● {nombre_local}  •  Vence en {lic['dias_restantes']}d"
            else:
                texto_badge = f"● {nombre_local}  •  {plan_txt}"
            self.badge_frame.configure(fg_color=T.WARNING_SOFT_BG, border_color=T.WARNING_SOFT_BORDER)
            self.lbl_badge.configure(text=texto_badge, text_color=T.WARNING_TEXT)
            self.badge_frame.pack(pady=(2, 0))
            self.btn_activate_link.configure(text="Renovar o cambiar código de licencia")
        elif estado in ("SUSPENDIDA", "VENCIDA"):
            etiqueta = f"{nombre_local}  •  " if nombre_local else ""
            self.badge_frame.configure(fg_color=T.DANGER_SOFT_BG, border_color=T.DANGER_SOFT_BORDER)
            self.lbl_badge.configure(text=f"■ {etiqueta}Licencia {estado.capitalize()}", text_color=T.DANGER_TEXT)
            self.badge_frame.pack(pady=(2, 0))
            self.btn_activate_link.configure(text="Ingresar código de renovación")
        else:
            self.badge_frame.configure(fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_SUBTLE)
            self.lbl_badge.configure(text="• Equipo pendiente de activación", text_color=T.TEXT_SECONDARY)
            self.badge_frame.pack(pady=(2, 0))
            self.btn_activate_link.configure(text="¿Tienes un código de activación? Activar local")

        # Cargar credenciales recordadas si existen
        creds = licensing.cargar_credenciales_recordadas()
        self.entry_user.delete(0, tk.END)
        self.entry_pass.delete(0, tk.END)
        if creds and creds.get("usuario"):
            self.entry_user.insert(0, creds["usuario"])
            self.entry_pass.insert(0, creds.get("clave", ""))
            self.var_remember.set(True)
        else:
            self.var_remember.set(False)

        self.after(60, lambda: self.entry_user.focus_set() if self.winfo_exists() else None)

    def _clear_banners(self):
        self.banner_error.pack_forget()
        self.banner_success.pack_forget()

    def show_error(self, message):
        self.banner_success.pack_forget()
        self.lbl_error.configure(text=message)
        self.banner_error.pack(fill=tk.X, pady=(0, 10), before=self.lbl_user_title)

    def show_success(self, message):
        self.banner_error.pack_forget()
        self.lbl_success.configure(text=message)
        self.banner_success.pack(fill=tk.X, pady=(0, 10), before=self.lbl_user_title)

    def _toggle_password(self):
        self._password_visible = not self._password_visible
        self.entry_pass.configure(show="" if self._password_visible else "•")
        self.btn_toggle_pass.configure(text="Ocultar" if self._password_visible else "Ver")
        self.entry_pass.focus_set()

    # ==========================================
    # AUTENTICACIÓN Y ENLACES COMERCIALES
    # ==========================================

    def _do_login(self):
        self._clear_banners()
        lic = licensing.obtener_estado_licencia()
        if not lic["permitido"]:
            self.show_error(lic["mensaje"])
            return

        user = self.entry_user.get().strip()
        password = self.entry_pass.get().strip()
        if not user or not password:
            self.show_error("Ingresa tu usuario y contraseña para continuar.")
            return

        usuario_auth = database.verificar_usuario(user, password)
        if not usuario_auth:
            self.show_error("Usuario o contraseña incorrectos.")
            self.entry_pass.delete(0, tk.END)
            self.entry_pass.focus_set()
            return

        if self.var_remember.get():
            licensing.guardar_credenciales_recordadas(user, password)
        else:
            licensing.limpiar_credenciales_recordadas()

        self.on_login_success(usuario_auth)

    def _solicitar_acceso_whatsapp(self):
        url = licensing.build_vendor_access_request_url()
        try:
            webbrowser.open(url)
            self.show_success(
                f"Se abrió WhatsApp ({licensing.formatear_whatsapp_vendedor()}) para solicitar acceso para tu local."
            )
        except Exception:
            self.show_error(
                f"No se pudo abrir el navegador. Escríbenos por WhatsApp al {licensing.formatear_whatsapp_vendedor()}."
            )

    def _mostrar_ayuda_clave(self):
        usuario_ingresado = self.entry_user.get().strip()
        win = crear_dialogo(self.app.root, f"{APP_NAME} — Recuperación de acceso", width=440, height=280)

        card = ctk.CTkFrame(win, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card, text="¿Olvidaste tu contraseña?", font=T.font(14, "bold"), text_color=TEXT_PRIMARY
        ).pack(anchor=tk.W, padx=18, pady=(16, 8))

        ayuda = (
            "• Si eres Cajero o Mesero: pídele al Administrador de tu local que restablezca tu clave desde Usuarios.\n\n"
            f"• Si eres Administrador del local: escríbenos por WhatsApp al {licensing.formatear_whatsapp_vendedor()} "
            "para verificar tu titularidad y restablecer tu acceso."
        )
        ctk.CTkLabel(
            card, text=ayuda, font=T.font(10), text_color=TEXT_SECONDARY, wraplength=365, justify=tk.LEFT
        ).pack(anchor=tk.W, padx=18, pady=(0, 14))

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill=tk.X, padx=18, pady=(4, 14))

        def abrir_soporte():
            webbrowser.open(licensing.build_vendor_password_support_url(usuario_ingresado))
            win.destroy()
            self.show_success("Se abrió WhatsApp de soporte para restablecer tu acceso.")

        ctk.CTkButton(
            btns, text="Cerrar", width=96, height=38, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=TEXT_PRIMARY, font=T.font(10, "bold"),
            command=win.destroy,
        ).pack(side=tk.LEFT)

        ctk.CTkButton(
            btns, text="Escribir por WhatsApp", height=38, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, font=T.font(10, "bold"),
            command=abrir_soporte,
        ).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(10, 0))

    # ==========================================
    # ACTIVACIÓN CON CÓDIGO FIRMADO (CLIENTE)
    # ==========================================

    def _abrir_modal_activacion(self):
        cfg_actual = database.obtener_configuracion()
        cant_usuarios = database.obtener_cantidad_usuarios()
        solo_renovar = bool(cfg_actual and cant_usuarios > 0)

        alto = 295 if solo_renovar else 530
        win = crear_dialogo(
            self.app.root,
            f"{APP_NAME} — {'Renovar Licencia' if solo_renovar else 'Activar Local'}",
            width=470,
            height=alto,
        )

        card = ctk.CTkFrame(win, fg_color=CARD_BG, border_color=CARD_BORDER, border_width=1, corner_radius=T.RADIUS_PANEL)
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        titulo = "Renovar licencia de Ronda" if solo_renovar else "Activar Ronda en este equipo"
        sub = (
            "Pega el código de renovación enviado por tu asesor comercial."
            if solo_renovar
            else "Ingresa tu código de activación y crea tu cuenta de dueño para comenzar."
        )
        ctk.CTkLabel(card, text=titulo, font=T.font(14, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, padx=18, pady=(14, 2))
        ctk.CTkLabel(card, text=sub, font=T.font(10), text_color=TEXT_MUTED, wraplength=400, justify=tk.LEFT).pack(anchor=tk.W, padx=18, pady=(0, 10))

        ctk.CTkLabel(card, text="Código de Activación *", font=T.font(10, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, padx=18, pady=(2, 2))
        ent_code = ctk.CTkEntry(
            card, placeholder_text="RND-ANU-20271228-XXXX-XXXXXXXX", placeholder_text_color=TEXT_MUTED,
            height=38, corner_radius=T.RADIUS_CONTROL,
            fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=("Consolas", 11, "bold"),
        )
        ent_code.pack(fill=tk.X, padx=18, pady=(0, 8))
        ent_code.focus_set()

        ent_nombre = None
        combo_tipo = None
        ent_wpp = None
        ent_admin_u = None
        ent_admin_p = None
        chk_cat = None

        if not solo_renovar:
            ctk.CTkLabel(card, text="Nombre de tu Estanco o Resto-bar *", font=T.font(10, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, padx=18, pady=(2, 2))
            ent_nombre = ctk.CTkEntry(
                card, placeholder_text="Ej. Estanco La 33", placeholder_text_color=TEXT_MUTED,
                height=36, corner_radius=T.RADIUS_CONTROL,
                fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(11),
            )
            ent_nombre.pack(fill=tk.X, padx=18, pady=(0, 8))

            row1 = ctk.CTkFrame(card, fg_color="transparent")
            row1.pack(fill=tk.X, padx=18, pady=(0, 8))

            col_l = ctk.CTkFrame(row1, fg_color="transparent")
            col_l.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
            ctk.CTkLabel(col_l, text="Tipo de negocio", font=T.font(10, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, pady=(0, 2))
            combo_tipo = ctk.CTkComboBox(
                col_l,
                values=["Estanco / Resto-bar", "Estanco / Licorera", "Resto-bar / Gastrobar", "Bar / Discoteca"],
                height=36, corner_radius=T.RADIUS_CONTROL,
                fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY,
                button_color=T.SURFACE_SUBTLE, button_hover_color=T.NEUTRAL_HOVER,
                dropdown_fg_color=CARD_BG, dropdown_text_color=TEXT_PRIMARY, dropdown_hover_color=T.SELECTED_BG,
                font=T.font(10),
            )
            combo_tipo.pack(fill=tk.X)
            combo_tipo.set("Estanco / Resto-bar")

            col_r = ctk.CTkFrame(row1, fg_color="transparent")
            col_r.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
            ctk.CTkLabel(col_r, text="WhatsApp dueño (cierres)", font=T.font(10, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, pady=(0, 2))
            ent_wpp = ctk.CTkEntry(
                col_r, placeholder_text="300 123 4567", placeholder_text_color=TEXT_MUTED,
                height=36, corner_radius=T.RADIUS_CONTROL,
                fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10),
            )
            ent_wpp.pack(fill=tk.X)

            row2 = ctk.CTkFrame(card, fg_color="transparent")
            row2.pack(fill=tk.X, padx=18, pady=(0, 8))

            col_u = ctk.CTkFrame(row2, fg_color="transparent")
            col_u.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
            ctk.CTkLabel(col_u, text="Usuario Administrador *", font=T.font(10, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, pady=(0, 2))
            ent_admin_u = ctk.CTkEntry(
                col_u, placeholder_text="admin", placeholder_text_color=TEXT_MUTED,
                height=36, corner_radius=T.RADIUS_CONTROL,
                fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10),
            )
            ent_admin_u.pack(fill=tk.X)

            col_p = ctk.CTkFrame(row2, fg_color="transparent")
            col_p.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
            ctk.CTkLabel(col_p, text="Contraseña / PIN *", font=T.font(10, "bold"), text_color=TEXT_PRIMARY).pack(anchor=tk.W, pady=(0, 2))
            ent_admin_p = ctk.CTkEntry(
                col_p, placeholder_text="Mín. 4 dígitos", placeholder_text_color=TEXT_MUTED,
                show="•", height=36, corner_radius=T.RADIUS_CONTROL,
                fg_color=INPUT_BG, border_color=INPUT_BORDER, text_color=TEXT_PRIMARY, font=T.font(10),
            )
            ent_admin_p.pack(fill=tk.X)

            chk_cat = ctk.CTkCheckBox(
                card,
                text="Cargar catálogo inicial de licores, cervezas y combos",
                font=T.font(10, "bold"),
                text_color=TEXT_SECONDARY,
                fg_color=ACCENT_GOLD,
                hover_color=ACCENT_GOLD_HOVER,
                checkmark_color=ACCENT_ON_GOLD,
                border_color=INPUT_BORDER,
            )
            chk_cat.pack(anchor=tk.W, padx=18, pady=(4, 8))
            chk_cat.select()

        lbl_msg = ctk.CTkLabel(card, text="", font=T.font(10, "bold"), text_color=T.DANGER_TEXT, wraplength=400, justify=tk.LEFT)
        lbl_msg.pack(anchor=tk.W, padx=18, pady=(0, 4))

        def aplicar_codigo():
            ok, msg = licensing.activar_local_con_codigo(
                codigo=ent_code.get().strip(),
                nombre_local=ent_nombre.get().strip() if ent_nombre else "",
                tipo_negocio=combo_tipo.get() if combo_tipo else "Estanco / Resto-bar",
                whatsapp_dueno=ent_wpp.get().strip() if ent_wpp else "",
                admin_usuario=ent_admin_u.get().strip() if ent_admin_u else "",
                admin_clave=ent_admin_p.get().strip() if ent_admin_p else "",
                cargar_catalogo=bool(chk_cat.get() == 1) if chk_cat else False,
            )
            if not ok:
                lbl_msg.configure(text=msg, text_color=T.DANGER_TEXT)
                return

            u_creado = ent_admin_u.get().strip() if ent_admin_u else ""
            win.destroy()
            self.app.config = database.obtener_configuracion()
            self.app.cargar_datos()
            self.refresh()
            if u_creado:
                self.entry_user.delete(0, tk.END)
                self.entry_user.insert(0, u_creado)
                self.entry_pass.focus_set()
            self.show_success(msg)

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill=tk.X, padx=18, pady=(6, 14))

        ctk.CTkButton(
            btns, text="Cancelar", width=100, height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=TEXT_PRIMARY, font=T.font(10, "bold"),
            command=win.destroy,
        ).pack(side=tk.LEFT)

        ctk.CTkButton(
            btns, text="Activar Licencia", height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL,
            fg_color=ACCENT_GOLD, hover_color=ACCENT_GOLD_HOVER, text_color=ACCENT_ON_GOLD, font=T.font(11, "bold"),
            command=aplicar_codigo,
        ).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(10, 0))

    # ==========================================
    # ACCESO SECRETO AL PANEL MAESTRO DEL CREADOR
    # ==========================================

    def _on_logo_click(self, _event=None):
        now = time.monotonic()
        if now - self._last_logo_tap > self.SECRET_CLICK_WINDOW_SEC:
            self._logo_taps = 0
        self._last_logo_tap = now
        self._logo_taps += 1
        if self._logo_taps >= self.SECRET_LOGO_CLICKS:
            self._logo_taps = 0
            self.open_creator_panel()

    def open_creator_panel(self):
        from modules.creator_panel import abrir_panel_maestro
        abrir_panel_maestro(self.app, on_changed=self._on_creator_changed, on_enter_local=self.on_login_success)

    def _on_creator_changed(self, mensaje=""):
        self.refresh()
        if mensaje:
            self.show_success(mensaje)
