"""
Ronda - Control para Estancos y Resto-bares
Punto de Entrada Principal: orquesta módulos, identidad visual y control de roles.
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import database
import os
import sys
import shutil

from utils.network import verificar_conexion_async
from utils.fiscal import obtener_label_id_fiscal
from utils.branding import (
    APP_NAME, APP_TAGLINE, BRAND_DARK, BRAND_GOLD,
    aplicar_icono_ventana, cargar_logo_ctk, cargar_icono_ctk,
)
from utils import updater
from modules import config as config_module
from modules.login_view import LoginView
from modules.inventario import InventarioTab
from modules.pos import PosTab
from modules.mesas import MesasTab
from modules.reportes import ReportesTab
from modules.proveedores import ProveedoresTab
from modules.caja import CajaTab
from modules.creditos import CreditosTab


class _SidebarNavigator:
    """Enrutador de vistas en la barra lateral Obsidiana compatible con notebook.set/get/tab."""

    def __init__(self, container):
        self._container = container
        self._frames = {}
        self._buttons = {}
        self._icons = {}
        self._current = None

    def register(self, key, frame, button, icon_name):
        self._frames[key] = frame
        self._buttons[key] = button
        self._icons[key] = icon_name

    def tab(self, key):
        return self._frames[key]

    def get(self):
        return self._current or ""

    def set(self, key):
        if key not in self._frames:
            raise ValueError(f"Vista desconocida: {key}")
        if self._current and self._current in self._frames:
            self._frames[self._current].pack_forget()
        self._current = key
        self._frames[key].pack(fill=tk.BOTH, expand=True)
        self._refrescar_botones()

    def _refrescar_botones(self):
        from utils import theme as T
        for k, btn in self._buttons.items():
            activo = (k == self._current)
            icon_name = self._icons.get(k, "cart")
            img = cargar_icono_ctk(icon_name, "dark" if activo else "light", (18, 18))
            btn.configure(
                fg_color=T.SIDEBAR_ACTIVE_BG if activo else "transparent",
                hover_color=T.SIDEBAR_ACTIVE_HOVER if activo else T.SIDEBAR_HOVER,
                text_color=T.SIDEBAR_ACTIVE_TEXT if activo else T.SIDEBAR_TEXT,
                font=("Segoe UI", 12, "bold") if activo else ("Segoe UI", 12),
                image=img,
            )


class InventarioApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)

        # Tamaño adaptativo amplio para barra lateral + grilla visual + pedido actual
        self.root.update_idletasks()
        sw = max(1060, self.root.winfo_screenwidth())
        sh = max(660, self.root.winfo_screenheight())
        w = min(1360, sw - 40)
        h = min(780, sh - 60)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 10)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(1060, 640)
        from utils import theme as T
        self.root.configure(fg_color=T.CANVAS_BG)
        aplicar_icono_ventana(self.root)

        # Verificar y migrar datos de versiones anteriores antes de inicializar la base de datos
        self.verificar_y_migrar_datos()

        database.init_db()
        self.config = database.obtener_configuracion()

        import customtkinter as ctk
        tema_inicial = self.config.get("tema") if (self.config and self.config.get("tema")) else "Light"
        ctk.set_appearance_mode(tema_inicial)

        self.carrito = []
        self.selected_cost_price = 0.0
        self.selected_sell_price = 0.0
        self.imagen_ruta_form = ""
        self.current_user = None
        self.usuario_actual_id = None
        self._en_login = True
        self._syncing_theme_switch = False

        self.crear_interfaz()
        self.cargar_datos()
        self.pos_actualizar_alertas_pestaña()

        # Vista de Login embebida (estilo Kredia: abre directo, cero popups cortados)
        self.login_view = LoginView(self.root, self, on_login_success=self.completar_login)
        self.mostrar_vista_login()

        # Atajo secreto Ctrl+Shift+R para Panel Maestro del Creador cuando está en Login
        def _shortcut_creator(_event=None):
            if self._en_login and hasattr(self, "login_view"):
                self.login_view.open_creator_panel()
                return "break"
            return None

        self.root.bind("<Control-Shift-R>", _shortcut_creator)
        self.root.bind("<Control-Shift-r>", _shortcut_creator)

        # Buscar actualizaciones y mensajes globales en segundo plano
        updater.buscar_actualizaciones(self)

        # Iniciar sincronización en la nube en segundo plano (solo si el creador la configuró)
        from utils import sync
        sync.iniciar_hilo_sincronizacion(self)

    # ==========================================
    # TRANSICIÓN LOGIN <-> ESPACIO DE TRABAJO
    # ==========================================
    def mostrar_vista_login(self):
        self._en_login = True
        if hasattr(self, "workspace_frame"):
            self.workspace_frame.pack_forget()
        self.root.title(APP_NAME)
        self.login_view.pack(fill=tk.BOTH, expand=True)
        self.login_view.refresh()
        config_module._traer_al_frente(self.root)

    def completar_login(self, usuario_autenticado):
        import customtkinter as ctk

        self.current_user = usuario_autenticado
        self.usuario_actual_id = usuario_autenticado["id"]
        self.config = database.obtener_configuracion()
        self._en_login = False

        tema = self.config.get("tema") if (self.config and self.config.get("tema")) else "Light"
        ctk.set_appearance_mode(tema)
        self.actualizar_estilos_treeview()
        self._sincronizar_switch_tema()

        self.login_view.pack_forget()
        self.workspace_frame.pack(fill=tk.BOTH, expand=True)
        self.cargar_datos()
        self.aplicar_permisos_rol()
        config_module._traer_al_frente(self.root)
        self.root.after(1200, self.verificar_stock_bajo_inicio)

    # ==========================================
    # ROLES Y SEGURIDAD ANTIFRAUDE
    # ==========================================
    def es_admin(self):
        if not self.current_user:
            return True
        return self.current_user.get("rol") == "Administrador"

    def solicitar_autorizacion_admin(self, motivo="Esta acción requiere autorización de Administrador."):
        return config_module.solicitar_autorizacion_admin(self, motivo)

    def actualizar_titulo_ventana(self):
        empresa = self.config["nombre_empresa"] if self.config else "Mi Negocio"
        emp_corta = (empresa[:18] + "…") if len(empresa) > 19 else empresa
        if self.current_user:
            nom = self.current_user.get("nombre") or self.current_user.get("usuario")
            rol = self.current_user.get("rol", "")
            self.root.title(f"{APP_NAME}  •  {empresa}  |  {nom} ({rol})")
            if hasattr(self, "lbl_header_usuario"):
                nom_corto = (nom[:15] + "…") if len(nom) > 16 else nom
                self.lbl_header_usuario.configure(text=nom_corto)
            if hasattr(self, "lbl_header_rol"):
                self.lbl_header_rol.configure(text=rol)
        else:
            self.root.title(f"{APP_NAME}  •  {empresa}")
            if hasattr(self, "lbl_header_usuario"):
                self.lbl_header_usuario.configure(text="")
            if hasattr(self, "lbl_header_rol"):
                self.lbl_header_rol.configure(text="")
        if hasattr(self, "lbl_header_empresa"):
            self.lbl_header_empresa.configure(text=emp_corta)

    def _sincronizar_switch_tema(self):
        if not hasattr(self, "switch_tema"):
            return
        import customtkinter as ctk
        modo_real = ctk.get_appearance_mode()
        self._syncing_theme_switch = True
        try:
            if modo_real == "Dark":
                self.switch_tema.select()
            else:
                self.switch_tema.deselect()
        finally:
            self._syncing_theme_switch = False

    def _on_switch_tema(self):
        if self._syncing_theme_switch:
            return
        self.alternar_tema_rapido()

    def alternar_tema_rapido(self):
        import customtkinter as ctk
        actual = ctk.get_appearance_mode()
        nuevo = "Light" if actual == "Dark" else "Dark"
        ctk.set_appearance_mode(nuevo)
        self.actualizar_estilos_treeview()
        self._sincronizar_switch_tema()
        if self.config:
            c = self.config
            database.guardar_configuracion(
                c["nombre_empresa"], c["propietario"], c["telefono"], c["direccion"],
                c["mensaje_ticket"], c["impresora_ticket"], c["pais_operacion"],
                c["supabase_url"], c["supabase_key"], nuevo,
                c.get("whatsapp_dueno", ""), c.get("propina_porcentaje", 10.0), c.get("tipo_negocio", "Estanco / Resto-bar")
            )
            self.config["tema"] = nuevo

    def aplicar_permisos_rol(self):
        self.actualizar_titulo_ventana()
        if hasattr(self, "btn_header_ajustes"):
            if self.es_admin():
                self.btn_header_ajustes.pack(fill=tk.X, padx=12, pady=(0, 2))
            else:
                self.btn_header_ajustes.pack_forget()
        if hasattr(self, "inventario_controller"):
            self.inventario_controller.aplicar_permisos_rol()
        if hasattr(self, "reportes_controller"):
            self.reportes_controller.aplicar_permisos_rol()
        if hasattr(self, "caja_controller"):
            self.caja_controller.verificar_estado()
        # Aterrizar en Venta Rápida al iniciar sesión
        try:
            self.notebook.set(" 🛒 Venta Rápida ")
            self.on_tab_changed()
        except Exception:
            pass

    # ==========================================
    # DELEGACIÓN A MÓDULO DE CONFIGURACIÓN
    # ==========================================
    def mostrar_configuracion_inicial(self):
        config_module.mostrar_configuracion_inicial(self)

    def mostrar_registro_administrador(self):
        config_module.mostrar_registro_administrador(self)

    def mostrar_login(self):
        config_module.mostrar_login(self)

    def cerrar_sesion(self):
        config_module.cerrar_sesion(self)

    def mostrar_editar_configuracion(self):
        config_module.mostrar_editar_configuracion(self)

    def mostrar_splash(self, config):
        config_module.mostrar_splash(self, config)

    def mostrar_gestion_usuarios(self):
        from modules import usuarios as usuarios_module
        usuarios_module.mostrar_gestion_usuarios(self)

    # ==========================================
    # UTILIDADES DELEGADAS
    # ==========================================
    def obtener_ruta_imagenes(self):
        base_dir = os.path.dirname(os.path.abspath(database.DB_NAME))
        img_dir = os.path.join(base_dir, "imagenes_productos")
        os.makedirs(img_dir, exist_ok=True)
        return img_dir

    def verificar_y_migrar_datos(self):
        """Detecta instalaciones portables previas junto al ejecutable y migra silenciosamente sin bloquear el arranque."""
        if not getattr(sys, 'frozen', False):
            return

        db_dest_path = database.DB_NAME
        if os.path.exists(db_dest_path):
            return

        exe_dir = os.path.dirname(sys.executable)
        cwd_dir = os.getcwd()
        posibles_rutas_db = [
            os.path.join(exe_dir, "ronda.db"),
            os.path.join(cwd_dir, "ronda.db"),
            os.path.join(exe_dir, "inventario_pos.db"),
            os.path.join(cwd_dir, "inventario_pos.db"),
            os.path.join(exe_dir, "inventario_barberia.db"),
            os.path.join(cwd_dir, "inventario_barberia.db"),
        ]

        for ruta_origen in posibles_rutas_db:
            if os.path.exists(ruta_origen) and os.path.abspath(ruta_origen) != os.path.abspath(db_dest_path):
                try:
                    os.makedirs(os.path.dirname(db_dest_path), exist_ok=True)
                    shutil.copy2(ruta_origen, db_dest_path)
                    dir_imagenes_origen = os.path.join(os.path.dirname(ruta_origen), "imagenes_productos")
                    if os.path.exists(dir_imagenes_origen):
                        dir_imagenes_dest = self.obtener_ruta_imagenes()
                        for item in os.listdir(dir_imagenes_origen):
                            src_item = os.path.join(dir_imagenes_origen, item)
                            dst_item = os.path.join(dir_imagenes_dest, item)
                            if os.path.isdir(src_item):
                                shutil.copytree(src_item, dst_item, dirs_exist_ok=True)
                            else:
                                shutil.copy2(src_item, dst_item)
                    return
                except Exception as e:
                    print(f"Error en migración silenciosa: {e}")

    def verificar_conexion_async(self):
        def on_result(conectado):
            try:
                self.root.after(0, lambda: self.actualizar_indicador_conexion(conectado))
            except (RuntimeError, tk.TclError):
                pass
        verificar_conexion_async(on_result)

    def actualizar_indicador_conexion(self, conectado):
        if hasattr(self, "lbl_conexion_pos"):
            if conectado:
                self.lbl_conexion_pos.configure(text="● En línea", text_color=("#16A34A", "#4ADE80"))
            else:
                self.lbl_conexion_pos.configure(text="● Sin red (Local)", text_color=("#D97706", "#FBBF24"))

    def actualizar_labels_facturacion(self):
        if hasattr(self, "lbl_cliente_identificacion"):
            pais = self.config.get("pais_operacion", "Colombia") if self.config else "Colombia"
            self.lbl_cliente_identificacion.configure(text=obtener_label_id_fiscal(pais))

    # ==========================================
    # VISTA PREVIA DE IMAGEN (HELPER)
    # ==========================================
    def actualizar_vista_previa_label(self, label, ruta, tamano):
        try:
            if not ruta or not os.path.exists(ruta):
                label.config(image="", text="Sin imagen", compound="center")
                label.image = None
                return
            from PIL import Image, ImageTk
            img = Image.open(ruta)
            img.thumbnail(tamano, Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            label.config(image=photo, text="", compound="center")
            label.image = photo
        except Exception:
            label.config(image="", text="Error al cargar imagen", compound="center")
            label.image = None

    # ==========================================
    # INTERFAZ PRINCIPAL (BARRA LATERAL OBSIDIANA + VISTAS)
    # ==========================================
    def crear_interfaz(self):
        style = ttk.Style()
        style.theme_use("clam")
        self.actualizar_estilos_treeview()

        import customtkinter as ctk
        from utils import theme as T

        # Contenedor del espacio de trabajo (se muestra tras iniciar sesión)
        self.workspace_frame = ctk.CTkFrame(self.root, fg_color=T.CANVAS_BG, corner_radius=0)

        # ---- BARRA LATERAL OBSIDIANA (210px) ----
        self.sidebar = ctk.CTkFrame(self.workspace_frame, width=210, fg_color=T.SIDEBAR_BG, corner_radius=0)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        # Bloque de marca (Logo + RONDA + Nombre del negocio)
        brand_box = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand_box.pack(fill=tk.X, padx=14, pady=(18, 16))

        self._logo_header_img = cargar_logo_ctk((42, 42))
        if self._logo_header_img:
            ctk.CTkLabel(brand_box, text="", image=self._logo_header_img).pack(side=tk.LEFT, padx=(0, 10))

        brand_txt = ctk.CTkFrame(brand_box, fg_color="transparent")
        brand_txt.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ctk.CTkLabel(
            brand_txt, text=APP_NAME.upper(), font=("Segoe UI", 17, "bold"),
            text_color=BRAND_GOLD, anchor="w"
        ).pack(fill=tk.X)
        emp_raw = self.config["nombre_empresa"] if (self.config and self.config.get("nombre_empresa")) else "Mi Negocio"
        emp_corta = (emp_raw[:18] + "…") if len(emp_raw) > 19 else emp_raw
        self.lbl_header_empresa = ctk.CTkLabel(
            brand_txt, text=emp_corta, font=("Segoe UI", 11),
            text_color="#F1F5F9", anchor="w"
        )
        self.lbl_header_empresa.pack(fill=tk.X)

        # Contenedor de navegación principal
        nav_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(4, 8))

        # ---- PIE DE BARRA LATERAL (Ajustes, Modo noche, Perfil + Salir) ----
        bottom_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 12))

        ctk.CTkFrame(bottom_frame, height=1, fg_color=T.SIDEBAR_DIVIDER, corner_radius=0).pack(
            fill=tk.X, padx=14, pady=(0, 10)
        )

        # Slot dedicado para Ajustes (solo visible para Administrador)
        self.slot_ajustes = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        self.slot_ajustes.pack(fill=tk.X)
        icon_gear = cargar_icono_ctk("gear", "light", (17, 17))
        self.btn_header_ajustes = ctk.CTkButton(
            self.slot_ajustes, text="  Ajustes", image=icon_gear, compound="left", anchor="w",
            height=36, corner_radius=10, fg_color="transparent", hover_color=T.SIDEBAR_HOVER,
            text_color=T.SIDEBAR_TEXT, font=("Segoe UI", 12),
            command=self.mostrar_editar_configuracion,
        )

        # Fila Modo noche con Switch interactivo
        row_tema = ctk.CTkFrame(bottom_frame, fg_color="transparent", height=36)
        row_tema.pack(fill=tk.X, padx=18, pady=(4, 10))
        row_tema.pack_propagate(False)

        icon_moon = cargar_icono_ctk("moon", "light", (16, 16))
        if icon_moon:
            ctk.CTkLabel(row_tema, text="", image=icon_moon).pack(side=tk.LEFT, padx=(0, 8))
        ctk.CTkLabel(
            row_tema, text="Modo noche", font=("Segoe UI", 12),
            text_color=T.SIDEBAR_TEXT, anchor="w"
        ).pack(side=tk.LEFT)

        self.switch_tema = ctk.CTkSwitch(
            row_tema, text="", width=42, switch_width=38, switch_height=20,
            fg_color="#3B4252", progress_color=BRAND_GOLD,
            button_color="#F8FAFC", button_hover_color="#FFFFFF",
            command=self._on_switch_tema,
        )
        self.switch_tema.pack(side=tk.RIGHT)
        self._sincronizar_switch_tema()

        ctk.CTkFrame(bottom_frame, height=1, fg_color=T.SIDEBAR_DIVIDER, corner_radius=0).pack(
            fill=tk.X, padx=14, pady=(0, 10)
        )

        # Bloque de usuario y cierre de sesión
        user_row = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        user_row.pack(fill=tk.X, padx=14, pady=(0, 2))

        avatar = ctk.CTkFrame(user_row, width=36, height=36, corner_radius=18, fg_color="#64748B")
        avatar.pack(side=tk.LEFT, padx=(0, 10))
        avatar.pack_propagate(False)
        icon_user = cargar_icono_ctk("user", "light", (18, 18))
        ctk.CTkLabel(avatar, text="" if icon_user else "U", image=icon_user, text_color="#FFFFFF").pack(expand=True)

        user_info = ctk.CTkFrame(user_row, fg_color="transparent")
        user_info.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.lbl_header_usuario = ctk.CTkLabel(
            user_info, text="Administrador", font=("Segoe UI", 11, "bold"),
            text_color="#F8FAFC", anchor="w"
        )
        self.lbl_header_usuario.pack(fill=tk.X)
        self.lbl_header_rol = ctk.CTkLabel(
            user_info, text="Administrador", font=("Segoe UI", 10),
            text_color=T.SIDEBAR_MUTED, anchor="w"
        )
        self.lbl_header_rol.pack(fill=tk.X)

        icon_logout = cargar_icono_ctk("logout", "light", (16, 16))
        ctk.CTkButton(
            user_row, text="" if icon_logout else "Salir", image=icon_logout,
            width=30, height=30, corner_radius=8,
            fg_color="transparent", hover_color="#7F1D1D",
            text_color=T.SIDEBAR_MUTED, command=self.cerrar_sesion,
        ).pack(side=tk.RIGHT)

        # ---- CONTENEDOR PRINCIPAL DE VISTAS ----
        self.content_container = ctk.CTkFrame(self.workspace_frame, fg_color=T.CANVAS_BG, corner_radius=0)
        self.content_container.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.notebook = _SidebarNavigator(self.content_container)

        nav_items = [
            (" 🛒 Venta Rápida ", "Venta rápida", "cart"),
            (" 🍻 Mesas y Barra ", "Mesas y barra", "table"),
            (" 💰 Caja y Turnos ", "Caja y turnos", "cash_register"),
            (" 📓 Créditos ", "Créditos", "card"),
            (" 📦 Inventario ", "Inventario", "box"),
            (" 📊 Historial ", "Historial", "bars"),
            (" 🚚 Proveedores ", "Proveedores", "truck"),
            (" 📈 Analíticas ", "Analíticas", "trend"),
        ]
        self.tabs_orden = [key for key, _lbl, _ico in nav_items]

        def _ir_a_vista(tab_key):
            self.notebook.set(tab_key)
            self.on_tab_changed()

        for tab_key, label_ui, icon_name in nav_items:
            vista_frame = ctk.CTkFrame(self.content_container, fg_color=T.CANVAS_BG, corner_radius=0)
            btn_nav = ctk.CTkButton(
                nav_frame,
                text=f"  {label_ui}",
                image=cargar_icono_ctk(icon_name, "light", (18, 18)),
                compound="left",
                anchor="w",
                height=39,
                corner_radius=12,
                fg_color="transparent",
                hover_color=T.SIDEBAR_HOVER,
                text_color=T.SIDEBAR_TEXT,
                font=("Segoe UI", 12),
                command=lambda k=tab_key: _ir_a_vista(k),
            )
            btn_nav.pack(fill=tk.X, pady=2)
            self.notebook.register(tab_key, vista_frame, btn_nav, icon_name)

        self.tab_pos = self.notebook.tab(" 🛒 Venta Rápida ")
        self.tab_mesas = self.notebook.tab(" 🍻 Mesas y Barra ")
        self.tab_caja = self.notebook.tab(" 💰 Caja y Turnos ")
        self.tab_creditos = self.notebook.tab(" 📓 Créditos ")
        self.tab_inventario = self.notebook.tab(" 📦 Inventario ")
        self.tab_reportes = self.notebook.tab(" 📊 Historial ")
        self.tab_proveedores = self.notebook.tab(" 🚚 Proveedores ")
        self.tab_analiticas = self.notebook.tab(" 📈 Analíticas ")

        self.notebook.set(" 🛒 Venta Rápida ")

        # Inicializar controladores
        self.pos_controller = PosTab(self)
        self.mesas_controller = MesasTab(self)
        self.caja_controller = CajaTab(self)
        self.creditos_controller = CreditosTab(self)
        self.inventario_controller = InventarioTab(self)
        self.reportes_controller = ReportesTab(self)
        self.proveedores_controller = ProveedoresTab(self)

        self.configurar_atajos_teclado()

    def actualizar_estilos_treeview(self):
        style = ttk.Style()
        import customtkinter as ctk
        mode = ctk.get_appearance_mode()

        if mode == "Dark":
            bg_color, fg_color = "#151B26", "#F8FAFC"
            heading_bg, heading_fg = "#0D1017", "#F8FAFC"
            selected_bg, selected_fg = "#2D3748", "#FFFFFF"
        else:
            bg_color, fg_color = "#FFFFFF", "#111318"
            heading_bg, heading_fg = "#F1F3F5", "#334155"
            selected_bg, selected_fg = "#FFF7E6", "#78350F"

        style.configure("Treeview", background=bg_color, foreground=fg_color, fieldbackground=bg_color, font=("Segoe UI", 10), rowheight=30)
        style.configure("Treeview.Heading", background=heading_bg, foreground=heading_fg, font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[('selected', selected_bg)], foreground=[('selected', selected_fg)])

    def verificar_stock_bajo_inicio(self):
        if self._en_login or not self.current_user:
            return
        productos_bajos = database.obtener_productos_stock_bajo()
        if productos_bajos:
            msg = f"¡Atención! Tienes {len(productos_bajos)} producto(s) con stock por debajo del mínimo:\n\n"
            for p in productos_bajos[:6]:
                msg += f"• {p[2]} (Stock: {p[3]} / Mín: {p[4]})\n"
            if len(productos_bajos) > 6:
                msg += f"... y {len(productos_bajos) - 6} más."
            messagebox.showwarning("Alerta de Stock Bajo", msg)

    # ==========================================
    # ATAJOS DE TECLADO GLOBALES (F2 Buscar, Ctrl+1..8, F12 Cobrar)
    # ==========================================
    def configurar_atajos_teclado(self):
        def cambiar_tab(indice):
            if self._en_login:
                return
            if 0 <= indice < len(self.tabs_orden):
                try:
                    self.notebook.set(self.tabs_orden[indice])
                    self.on_tab_changed()
                except ValueError:
                    pass

        for idx in range(len(self.tabs_orden)):
            self.root.bind(f"<Control-Key-{idx + 1}>", lambda e, i=idx: cambiar_tab(i))
            if idx != 1:  # F2 se reserva para enfocar el buscador rápido en Venta rápida
                self.root.bind(f"<F{idx + 1}>", lambda e, i=idx: cambiar_tab(i))

        def atajo_f2(_e):
            if self._en_login:
                return
            tab_activa = self.notebook.get().strip()
            if tab_activa == "🛒 Venta Rápida" and hasattr(self, "pos_controller"):
                self.pos_controller.entry_busca_pos.focus_set()
                self.pos_controller.entry_busca_pos.select_range(0, tk.END)
            else:
                cambiar_tab(1)

        self.root.bind("<F2>", atajo_f2)

        def atajo_cobrar(_e):
            if self._en_login:
                return
            tab_activa = self.notebook.get().strip()
            if tab_activa == "🛒 Venta Rápida":
                self.pos_controller.pos_procesar_venta()
            elif tab_activa == "🍻 Mesas y Barra":
                self.mesas_controller.cobrar_mesa_completa()

        self.root.bind("<F12>", atajo_cobrar)

    # ==========================================
    # CARGA Y CAMBIO DE PESTAÑAS
    # ==========================================
    def cargar_datos(self):
        if hasattr(self, 'inventario_controller'):
            self.inventario_controller.cargar_datos(self.inventario_controller.entry_buscar.get())
        if hasattr(self, 'pos_controller'):
            self.pos_controller.actualizar_categorias_rapidas()
            self.pos_controller.pos_actualizar_lista_productos(self.pos_controller.entry_busca_pos.get())

    def pos_actualizar_alertas_pestaña(self):
        pass

    def on_tab_changed(self):
        tab_activa = self.notebook.get().strip()

        # Restringir Proveedores a Administradores
        if tab_activa == "🚚 Proveedores" and not self.es_admin():
            messagebox.showwarning("Acceso Restringido", "El módulo de Proveedores y Compras es exclusivo del Administrador.")
            self.notebook.set(" 🛒 Venta Rápida ")
            return

        if tab_activa == "📦 Inventario":
            self.inventario_controller.cargar_datos(self.inventario_controller.entry_buscar.get())
        elif tab_activa == "🛒 Venta Rápida":
            self.pos_controller.actualizar_categorias_rapidas()
            self.pos_controller.pos_actualizar_lista_productos(self.pos_controller.entry_busca_pos.get())
            self.pos_controller.pos_actualizar_tabla_carrito()
            self.verificar_conexion_async()
        elif tab_activa == "🍻 Mesas y Barra":
            self.mesas_controller.refrescar_todo()
        elif tab_activa == "📓 Créditos":
            self.creditos_controller.cargar_datos()
        elif tab_activa == "📊 Historial":
            self.reportes_controller.reporte_actualizar_datos()
        elif tab_activa == "📈 Analíticas":
            self.reportes_controller.analitica_actualizar_datos()
        elif tab_activa == "🚚 Proveedores":
            self.proveedores_controller.cargar_datos(self.proveedores_controller.entry_buscar.get())
        elif tab_activa == "💰 Caja y Turnos":
            self.caja_controller.verificar_estado()

    # ==========================================
    # RESPALDAR Y REINICIAR BASE DE DATOS
    # ==========================================
    def respaldar_base_datos(self):
        ok_adm, _ = self.solicitar_autorizacion_admin("Respaldar la base de datos requiere permisos de Administrador.")
        if not ok_adm:
            return
        nombre_negocio = "negocio"
        if self.config and self.config.get("nombre_empresa"):
            nombre_negocio = "".join([c for c in self.config["nombre_empresa"] if c.isalnum() or c in (" ", "_")]).strip().replace(" ", "_").lower()

        ruta_destino = filedialog.asksaveasfilename(
            defaultextension=".db",
            filetypes=[("Base de Datos", "*.db")],
            title="Guardar Respaldo de Base de Datos",
            initialfile=f"respaldo_ronda_{nombre_negocio}.db",
        )
        if not ruta_destino:
            return
        try:
            shutil.copy2(database.DB_NAME, ruta_destino)
            messagebox.showinfo("Respaldo Exitoso", f"Base de datos respaldada correctamente en:\n{ruta_destino}")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo respaldar la base de datos:\n{str(e)}")

    def reiniciar_sistema(self):
        ok_adm, _ = self.solicitar_autorizacion_admin("Vaciar el sistema requiere autorización de Administrador.")
        if not ok_adm:
            return
        if not messagebox.askyesno(
            "⚠️ ATENCIÓN: Reiniciar Ronda",
            "¿Estás absolutamente seguro de que deseas VACIAR TODO el sistema?\n\n"
            "Esto eliminará permanentemente productos, mesas abiertas, ventas, créditos y turnos.\n"
            "Úsalo solo para limpiar datos de prueba antes de entregar al cliente."
        ):
            return

        try:
            borrar_config = messagebox.askyesno(
                "Borrar Configuración de Empresa",
                "¿También deseas eliminar los datos de la empresa y usuarios para entregarlo limpio a un nuevo cliente?"
            )
            database.reiniciar_base_datos()

            if borrar_config:
                database.eliminar_configuracion()
                database.eliminar_usuarios()
                self.config = None
                self.current_user = None
                self.root.title(APP_NAME)

            img_dir = self.obtener_ruta_imagenes()
            if os.path.exists(img_dir):
                shutil.rmtree(img_dir)
                os.makedirs(img_dir, exist_ok=True)

            messagebox.showinfo("Sistema Reiniciado", "El sistema ha sido vaciado con éxito.")

            if borrar_config:
                self.mostrar_vista_login()
            else:
                self.cargar_datos()
                if hasattr(self, "mesas_controller"):
                    self.mesas_controller.refrescar_todo()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo reiniciar el sistema:\n{str(e)}")


def _reportar_error_fatal(exc_text):
    """Guarda el error en crash.log y muestra un cuadro nativo en Windows para no fallar en silencio."""
    try:
        appdata = os.environ.get("APPDATA")
        log_dir = os.path.join(appdata, "Ronda") if appdata else os.path.dirname(os.path.abspath(database.DB_NAME))
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "crash.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(exc_text)
    except Exception:
        log_path = "crash.log"

    if "--smoke-test" in sys.argv:
        sys.stderr.write(exc_text + "\n")
        return

    if sys.platform.startswith("win"):
        try:
            import ctypes
            resumen = exc_text.strip().splitlines()[-1] if exc_text.strip() else "Error inesperado"
            ctypes.windll.user32.MessageBoxW(
                0,
                f"Ronda encontró un error al iniciar:\n\n{resumen}\n\nDetalle guardado en:\n{log_path}",
                "Ronda — Error al iniciar",
                0x10,
            )
        except Exception:
            pass


def _ejecutar_smoke_test():
    """Prueba automatizada de arranque real (usada en CI Windows antes de publicar el .exe)."""
    import tempfile
    import customtkinter as ctk
    from utils import licensing

    fd, tmp_db = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.remove(tmp_db)
    database.DB_NAME = tmp_db

    try:
        ctk.set_appearance_mode("Light")
        ctk.set_default_color_theme("blue")
        root = ctk.CTk()
        app = InventarioApp(root)
        root.update_idletasks()
        root.update()

        # 1. Verificar estado inicial sin activar en LoginView embebido
        assert app._en_login is True
        lic0 = licensing.obtener_estado_licencia()
        assert lic0["estado"] == "SIN_ACTIVAR" and not lic0["permitido"]

        # 2. Generar y aplicar código de activación firmado offline (HMAC)
        codigo, _vence = licensing.generar_codigo_activacion("Anual")
        ok_act, msg_act = licensing.activar_local_con_codigo(
            codigo=codigo,
            nombre_local="Estanco Smoke Test",
            tipo_negocio="Estanco / Resto-bar",
            whatsapp_dueno="3001234567",
            admin_usuario="admin",
            admin_clave="1234",
            cargar_catalogo=True,
        )
        assert ok_act, f"Fallo activación: {msg_act}"
        lic1 = licensing.obtener_estado_licencia()
        assert lic1["permitido"] and lic1["estado"] == "ACTIVA"

        # 3. Verificar bloqueo por suspensión y reactivación
        licensing.guardar_licencia_manual("SUSPENDIDA", "Anual", "")
        assert not licensing.obtener_estado_licencia()["permitido"]
        licensing.guardar_licencia_manual("ACTIVA", "Anual", "")
        assert licensing.obtener_estado_licencia()["permitido"]

        # 4. Completar login (Login -> Workspace) y recorrer TODAS las pestañas
        user = database.verificar_usuario("admin", "1234")
        assert user is not None
        app.completar_login(user)
        assert app._en_login is False
        root.update_idletasks()
        root.update()

        for tab_name in app.tabs_orden:
            app.notebook.set(tab_name)
            app.on_tab_changed()
            root.update_idletasks()
            root.update()

        # 4b. Probar flujo interactivo de Venta rápida v1.4 (tarjetas, carrito, stepper, pagos, tema)
        app.notebook.set(" 🛒 Venta Rápida ")
        app.on_tab_changed()
        prods = database.obtener_productos_rapidos(limite=4)
        assert len(prods) >= 2
        for p in prods[:2]:
            app.pos_controller._agregar_rapido_click(p[0], p[1] or "", p[2], float(p[4]), p[8], p[3] or "", p[6])
        assert len(app.carrito) == 2
        app.pos_controller._ajustar_item_por_indice(0, 1)
        assert app.carrito[0]["cantidad"] == 2
        app.pos_controller._alternar_panel_cliente()
        app.pos_controller._alternar_panel_cliente()
        app.pos_controller._alternar_ajuste("propina")
        app.pos_controller.aplicar_propina_10()
        app.pos_controller._limpiar_ajuste_activo()
        for mp in ("Datáfono", "Transferencia", "Nequi", "Efectivo"):
            app.pos_controller._seleccionar_metodo_pago(mp)
        app.pos_controller.alternar_vista()
        app.pos_controller.alternar_vista()
        app.alternar_tema_rapido()
        app.alternar_tema_rapido()
        root.update_idletasks()
        root.update()

        # 5. Volver al Login limpiamente
        app.mostrar_vista_login()
        assert app._en_login is True
        root.update_idletasks()
        root.update()

        root.destroy()
        print("SMOKE_TEST_OK")
    finally:
        for path_clean in (tmp_db, os.path.join(os.path.dirname(tmp_db), "remembered_login.json")):
            if os.path.exists(path_clean):
                try:
                    os.remove(path_clean)
                except OSError:
                    pass


if __name__ == "__main__":
    import traceback
    try:
        if "--smoke-test" in sys.argv:
            _ejecutar_smoke_test()
            sys.exit(0)

        from utils import updater
        if updater.aplicar_actualizacion_pendiente():
            sys.exit(0)

        import customtkinter as ctk
        ctk.set_appearance_mode("Light")
        ctk.set_default_color_theme("blue")
        root = ctk.CTk()
        app = InventarioApp(root)
        root.mainloop()
    except Exception:
        _reportar_error_fatal(traceback.format_exc())
        sys.exit(1)

