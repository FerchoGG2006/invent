"""
Ronda - Control para Estancos y Resto-bares
Punto de Entrada Principal: orquesta módulos, identidad visual (tokens.json),
navegación lateral responsiva y control de roles.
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
from utils import theme as T
from utils.ui_components import (
    RondaTooltip,
    aplicar_estilos_treeview_global,
    aplicar_tags_treeview,
    instalar_scroll_global,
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
    """Enrutador de vistas en la barra lateral Carbón compatible con notebook.set/get/tab y modo compacto."""

    def __init__(self, container):
        self._container = container
        self._frames = {}
        self._buttons = {}
        self._labels = {}
        self._icons = {}
        self._current = None
        self._compact = False

    def register(self, key, frame, button, label_ui, icon_name):
        self._frames[key] = frame
        self._buttons[key] = button
        self._labels[key] = label_ui
        self._icons[key] = icon_name

    def tab(self, key):
        return self._frames[key]

    def get(self):
        return self._current or ""

    def set_compact(self, compact):
        self._compact = bool(compact)
        self._refrescar_botones()

    def set(self, key):
        if key not in self._frames:
            raise ValueError(f"Vista desconocida: {key}")
        if self._current and self._current in self._frames:
            self._frames[self._current].pack_forget()
        self._current = key
        self._frames[key].pack(fill=tk.BOTH, expand=True)
        self._refrescar_botones()

    def _refrescar_botones(self):
        for k, btn in self._buttons.items():
            activo = (k == self._current)
            icon_name = self._icons.get(k, "cart")
            label_ui = self._labels.get(k, "")
            img = cargar_icono_ctk(icon_name, "dark" if activo else "light", (19, 19))
            btn.configure(
                text="" if self._compact else f"  {label_ui}",
                anchor="center" if self._compact else "w",
                fg_color=T.SIDEBAR_ACTIVE_BG if activo else "transparent",
                hover_color=T.SIDEBAR_ACTIVE_HOVER if activo else T.SIDEBAR_HOVER,
                text_color=T.SIDEBAR_ACTIVE_TEXT if activo else T.SIDEBAR_TEXT,
                font=T.font(12, "bold") if activo else T.font(12),
                image=img,
            )


class InventarioApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)

        # Tamaño adaptativo para 1366x768, 1920x1080 y escalas 100%-150%
        self.root.update_idletasks()
        sw = max(1024, self.root.winfo_screenwidth())
        sh = max(620, self.root.winfo_screenheight())
        w = min(1440, sw - 40)
        h = min(820, sh - 60)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 10)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(900, 560)
        self.root.configure(fg_color=T.CANVAS_BG)
        aplicar_icono_ventana(self.root)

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
        self._sidebar_compact = False
        self._sidebar_manual_override = None  # None = auto por ancho, True/False = elegido por usuario
        self._resize_after_id = None
        self._last_viewport = (0, 0)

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
        self.root.bind("<Configure>", self._on_root_configure)
        instalar_scroll_global(self.root)

        updater.buscar_actualizaciones(self)

        from utils import sync
        sync.iniciar_hilo_sincronizacion(self)

    # ==========================================
    # ADAPTACIÓN RESPONSIVA (1440+, 1100-1439, <1100)
    # ==========================================
    def _on_root_configure(self, event):
        if event.widget is not self.root or self._en_login:
            return
        w, h = event.width, event.height
        if abs(w - self._last_viewport[0]) < 16 and abs(h - self._last_viewport[1]) < 16:
            return
        self._last_viewport = (w, h)
        if self._resize_after_id:
            try:
                self.root.after_cancel(self._resize_after_id)
            except Exception:
                pass
        self._resize_after_id = self.root.after(120, lambda: self.aplicar_layout_responsivo(w, h))

    def aplicar_layout_responsivo(self, width=None, height=None):
        self._resize_after_id = None
        if not hasattr(self, "sidebar"):
            return
        w = width or max(900, self.root.winfo_width())
        h = height or max(560, self.root.winfo_height())

        if self._sidebar_manual_override is not None:
            compact = self._sidebar_manual_override
        else:
            compact = w < 1180

        if compact != self._sidebar_compact:
            self._aplicar_estado_sidebar(compact)

        if hasattr(self, "pos_controller") and hasattr(self.pos_controller, "adaptar_viewport"):
            sidebar_w = 72 if self._sidebar_compact else 228
            self.pos_controller.adaptar_viewport(max(600, w - sidebar_w), h)

    def alternar_sidebar(self):
        self._sidebar_manual_override = not self._sidebar_compact
        self._aplicar_estado_sidebar(self._sidebar_manual_override)
        w = max(900, self.root.winfo_width())
        h = max(560, self.root.winfo_height())
        if hasattr(self, "pos_controller") and hasattr(self.pos_controller, "adaptar_viewport"):
            sidebar_w = 72 if self._sidebar_compact else 228
            self.pos_controller.adaptar_viewport(max(600, w - sidebar_w), h)

    def _aplicar_estado_sidebar(self, compact):
        self._sidebar_compact = bool(compact)
        self.sidebar.configure(width=72 if compact else 228)
        self.notebook.set_compact(compact)

        if compact:
            self.brand_txt.pack_forget()
            if getattr(self, "lbl_logo_sidebar", None):
                self.lbl_logo_sidebar.pack_forget()
                self.lbl_logo_sidebar.pack(side=tk.TOP, pady=(0, 6))
            self.btn_toggle_sidebar.pack_forget()
            self.btn_toggle_sidebar.configure(text="»", width=36, height=24)
            self.btn_toggle_sidebar.pack(side=tk.TOP)
            self.brand_box.pack_configure(padx=8, pady=(14, 8))

            if getattr(self, "lbl_moon", None):
                self.lbl_moon.pack_forget()
            self.lbl_tema_txt.pack_forget()
            self.row_tema.pack_configure(padx=10)
            self.switch_tema.pack_forget()
            self.switch_tema.configure(width=40, switch_width=36)
            self.switch_tema.pack(side=tk.TOP, pady=8)

            self.user_info.pack_forget()
            self.avatar_frame.pack_forget()
            self.user_row.pack_configure(padx=10)
            self.btn_logout_sidebar.pack_forget()
            self.btn_logout_sidebar.pack(side=tk.TOP)

            self.btn_header_ajustes.configure(text="", anchor="center")
        else:
            self.brand_box.pack_configure(padx=14, pady=(18, 14))
            self.btn_toggle_sidebar.pack_forget()
            if getattr(self, "lbl_logo_sidebar", None):
                self.lbl_logo_sidebar.pack_forget()
                self.lbl_logo_sidebar.pack(side=tk.LEFT, padx=(2, 10))
            if not self.brand_txt.winfo_ismapped():
                self.brand_txt.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.btn_toggle_sidebar.configure(text="«", width=26, height=26)
            self.btn_toggle_sidebar.pack(side=tk.RIGHT)

            self.row_tema.pack_configure(padx=16)
            self.switch_tema.pack_forget()
            if getattr(self, "lbl_moon", None) and not self.lbl_moon.winfo_ismapped():
                self.lbl_moon.pack(side=tk.LEFT, padx=(0, 8))
            if not self.lbl_tema_txt.winfo_ismapped():
                self.lbl_tema_txt.pack(side=tk.LEFT)
            self.switch_tema.configure(width=42, switch_width=38)
            self.switch_tema.pack(side=tk.RIGHT)

            self.user_row.pack_configure(padx=14)
            self.btn_logout_sidebar.pack_forget()
            if not self.avatar_frame.winfo_ismapped():
                self.avatar_frame.pack(side=tk.LEFT, padx=(0, 10))
            if not self.user_info.winfo_ismapped():
                self.user_info.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.btn_logout_sidebar.pack(side=tk.RIGHT)

            self.btn_header_ajustes.configure(text="  Ajustes", anchor="w")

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
        self.root.after(60, self.aplicar_layout_responsivo)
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

        # Actualizar vistas sensibles al tema (gráficos Matplotlib y estado de caja) sin reiniciar el pedido activo
        if hasattr(self, "reportes_controller") and self.notebook.get().strip() == "📈 Analíticas":
            self.reportes_controller.analitica_actualizar_datos()
        if hasattr(self, "caja_controller"):
            self.caja_controller.verificar_estado()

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
                self.btn_header_ajustes.pack(fill=tk.X, padx=10, pady=(0, 2))
            else:
                self.btn_header_ajustes.pack_forget()
        if hasattr(self, "inventario_controller"):
            self.inventario_controller.aplicar_permisos_rol()
        if hasattr(self, "reportes_controller"):
            self.reportes_controller.aplicar_permisos_rol()
        if hasattr(self, "caja_controller"):
            self.caja_controller.verificar_estado()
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
            try:
                if conectado:
                    self.lbl_conexion_pos.configure(text="● En línea", text_color=T.SUCCESS_TEXT)
                else:
                    self.lbl_conexion_pos.configure(text="▲ Sin conexión (Local)", text_color=T.WARNING_TEXT)
            except (tk.TclError, RuntimeError):
                pass

    def actualizar_labels_facturacion(self):
        if hasattr(self, "lbl_cliente_identificacion"):
            pais = self.config.get("pais_operacion", "Colombia") if self.config else "Colombia"
            self.lbl_cliente_identificacion.configure(text=obtener_label_id_fiscal(pais))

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
    # INTERFAZ PRINCIPAL (BARRA LATERAL CARBÓN + VISTAS)
    # ==========================================
    def crear_interfaz(self):
        style = ttk.Style()
        style.theme_use("clam")
        self.actualizar_estilos_treeview()

        import customtkinter as ctk

        self.workspace_frame = ctk.CTkFrame(self.root, fg_color=T.CANVAS_BG, corner_radius=0)

        # ---- BARRA LATERAL CARBÓN (228px expandida / 72px compacta) ----
        self.sidebar = ctk.CTkFrame(self.workspace_frame, width=228, fg_color=T.SIDEBAR_BG, corner_radius=0)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        # Bloque de marca (Copa 40px con margen libre + RONDA + Nombre dinámico del negocio)
        self.brand_box = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.brand_box.pack(fill=tk.X, padx=14, pady=(18, 14))

        self._logo_header_img = cargar_logo_ctk((40, 40))
        self.lbl_logo_sidebar = None
        if self._logo_header_img:
            self.lbl_logo_sidebar = ctk.CTkLabel(self.brand_box, text="", image=self._logo_header_img)
            self.lbl_logo_sidebar.pack(side=tk.LEFT, padx=(2, 10))

        self.brand_txt = ctk.CTkFrame(self.brand_box, fg_color="transparent")
        self.brand_txt.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ctk.CTkLabel(
            self.brand_txt, text=APP_NAME.upper(), font=T.font(17, "bold"),
            text_color=T.GOLD, anchor="w"
        ).pack(fill=tk.X)
        emp_raw = self.config["nombre_empresa"] if (self.config and self.config.get("nombre_empresa")) else "Mi Negocio"
        emp_corta = (emp_raw[:18] + "…") if len(emp_raw) > 19 else emp_raw
        self.lbl_header_empresa = ctk.CTkLabel(
            self.brand_txt, text=emp_corta, font=T.font(11),
            text_color=T.ON_COAL, anchor="w"
        )
        self.lbl_header_empresa.pack(fill=tk.X)

        # Botón discreto para contraer / expandir navegación en pantallas medianas
        self.btn_toggle_sidebar = ctk.CTkButton(
            self.brand_box, text="«", width=26, height=26, corner_radius=8,
            fg_color="transparent", hover_color=T.SIDEBAR_HOVER,
            text_color=T.SIDEBAR_MUTED, font=T.font(12, "bold"),
            command=self.alternar_sidebar,
        )
        self.btn_toggle_sidebar.pack(side=tk.RIGHT)
        RondaTooltip(self.btn_toggle_sidebar, "Contraer o expandir menú lateral")

        # Contenedor de navegación principal
        nav_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(4, 8))

        # ---- PIE DE BARRA LATERAL ANCLADO (Ajustes, Modo noche, Perfil + Salir) ----
        bottom_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 12))

        ctk.CTkFrame(bottom_frame, height=1, fg_color=T.SIDEBAR_DIVIDER, corner_radius=0).pack(
            fill=tk.X, padx=14, pady=(0, 10)
        )

        # Slot dedicado para Ajustes (solo visible para Administrador)
        self.slot_ajustes = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        self.slot_ajustes.pack(fill=tk.X)
        icon_gear = cargar_icono_ctk("gear", "light", (18, 18))
        self.btn_header_ajustes = ctk.CTkButton(
            self.slot_ajustes, text="  Ajustes", image=icon_gear, compound="left", anchor="w",
            height=40, corner_radius=T.RADIUS_CONTROL, fg_color="transparent", hover_color=T.SIDEBAR_HOVER,
            text_color=T.SIDEBAR_TEXT, font=T.font(12),
            command=self.mostrar_editar_configuracion,
        )
        RondaTooltip(self.btn_header_ajustes, "Ajustes del negocio (Solo Administrador)")

        # Fila Modo noche con Switch interactivo
        self.row_tema = ctk.CTkFrame(bottom_frame, fg_color="transparent", height=40)
        self.row_tema.pack(fill=tk.X, padx=16, pady=(2, 8))
        self.row_tema.pack_propagate(False)

        icon_moon = cargar_icono_ctk("moon", "light", (17, 17))
        self.lbl_moon = None
        if icon_moon:
            self.lbl_moon = ctk.CTkLabel(self.row_tema, text="", image=icon_moon)
            self.lbl_moon.pack(side=tk.LEFT, padx=(0, 8))
            self.lbl_moon.bind("<Button-1>", lambda _e: self.alternar_tema_rapido())
            RondaTooltip(self.lbl_moon, "Cambiar entre modo día y modo noche")
        self.lbl_tema_txt = ctk.CTkLabel(
            self.row_tema, text="Modo noche", font=T.font(12),
            text_color=T.SIDEBAR_TEXT, anchor="w"
        )
        self.lbl_tema_txt.pack(side=tk.LEFT)

        self.switch_tema = ctk.CTkSwitch(
            self.row_tema, text="", width=42, switch_width=38, switch_height=20,
            fg_color=T.SIDEBAR_DIVIDER, progress_color=T.GOLD,
            button_color=T.ON_COAL, button_hover_color=T.SUN,
            command=self._on_switch_tema,
        )
        self.switch_tema.pack(side=tk.RIGHT)
        RondaTooltip(self.switch_tema, "Activar o desactivar Modo noche")
        self._sincronizar_switch_tema()

        ctk.CTkFrame(bottom_frame, height=1, fg_color=T.SIDEBAR_DIVIDER, corner_radius=0).pack(
            fill=tk.X, padx=14, pady=(0, 10)
        )

        # Bloque de usuario y cierre de sesión siempre accesible
        self.user_row = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        self.user_row.pack(fill=tk.X, padx=14, pady=(0, 2))

        self.avatar_frame = ctk.CTkFrame(self.user_row, width=36, height=36, corner_radius=18, fg_color=T.SIDEBAR_DIVIDER)
        self.avatar_frame.pack(side=tk.LEFT, padx=(0, 10))
        self.avatar_frame.pack_propagate(False)
        icon_user = cargar_icono_ctk("user", "light", (18, 18))
        ctk.CTkLabel(self.avatar_frame, text="" if icon_user else "U", image=icon_user, text_color=T.ON_COAL).pack(expand=True)

        self.user_info = ctk.CTkFrame(self.user_row, fg_color="transparent")
        self.user_info.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.lbl_header_usuario = ctk.CTkLabel(
            self.user_info, text="Administrador", font=T.font(11, "bold"),
            text_color=T.ON_COAL, anchor="w"
        )
        self.lbl_header_usuario.pack(fill=tk.X)
        self.lbl_header_rol = ctk.CTkLabel(
            self.user_info, text="Administrador", font=T.font(10),
            text_color=T.SIDEBAR_MUTED, anchor="w"
        )
        self.lbl_header_rol.pack(fill=tk.X)

        icon_logout = cargar_icono_ctk("logout", "light", (17, 17))
        self.btn_logout_sidebar = ctk.CTkButton(
            self.user_row, text="" if icon_logout else "Salir", image=icon_logout,
            width=36, height=36, corner_radius=T.RADIUS_CONTROL,
            fg_color="transparent", hover_color=T.DANGER_SOLID_BG,
            text_color=T.SIDEBAR_MUTED, command=self.cerrar_sesion,
        )
        self.btn_logout_sidebar.pack(side=tk.RIGHT)
        RondaTooltip(self.btn_logout_sidebar, "Cerrar sesión (Salir)")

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
                image=cargar_icono_ctk(icon_name, "light", (19, 19)),
                compound="left",
                anchor="w",
                height=T.HEIGHT_BUTTON,
                corner_radius=12,
                fg_color="transparent",
                hover_color=T.SIDEBAR_HOVER,
                text_color=T.SIDEBAR_TEXT,
                font=T.font(12),
                command=lambda k=tab_key: _ir_a_vista(k),
            )
            btn_nav.pack(fill=tk.X, pady=2)
            RondaTooltip(btn_nav, label_ui)
            self.notebook.register(tab_key, vista_frame, btn_nav, label_ui, icon_name)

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

        self.actualizar_estilos_treeview()
        self.configurar_atajos_teclado()

    def actualizar_estilos_treeview(self):
        aplicar_estilos_treeview_global()
        for attr in ("pos_controller", "inventario_controller", "mesas_controller", "caja_controller", "creditos_controller", "reportes_controller"):
            ctrl = getattr(self, attr, None)
            if not ctrl:
                continue
            for tbl_name in ("tabla", "tabla_items", "tabla_reporte"):
                tbl = getattr(ctrl, tbl_name, None)
                if tbl is not None:
                    aplicar_tags_treeview(tbl)
            if hasattr(ctrl, "refrescar_tema"):
                ctrl.refrescar_tema()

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
            if idx != 1:  # F2 reservado para enfocar búsqueda en Venta rápida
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
            self.pos_controller.invalidar_cache_catalogo()
            self.pos_controller.actualizar_categorias_rapidas()
            self.pos_controller.pos_actualizar_lista_productos(self.pos_controller.entry_busca_pos.get())

    def pos_actualizar_alertas_pestaña(self):
        pass

    def on_tab_changed(self):
        tab_activa = self.notebook.get().strip()

        if tab_activa == "🚚 Proveedores" and not self.es_admin():
            messagebox.showwarning("Acceso Restringido", "El módulo de Proveedores y Compras es exclusivo del Administrador.")
            self.notebook.set(" 🛒 Venta Rápida ")
            return

        if tab_activa == "📦 Inventario":
            self.inventario_controller.cargar_datos(self.inventario_controller.entry_buscar.get())
        elif tab_activa == "🛒 Venta Rápida":
            if getattr(self.pos_controller, "_cache_dirty", True):
                self.pos_controller.actualizar_categorias_rapidas()
                self.pos_controller.pos_actualizar_lista_productos(self.pos_controller.entry_busca_pos.get())
            self.pos_controller.pos_actualizar_tabla_carrito()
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

    if "--smoke-test" in sys.argv or "--capture-screenshots" in sys.argv:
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


def _capturar_win32_printwindow(root):
    """Captura directa de ventana en Windows 64-bit mediante PrintWindow (PW_RENDERFULLCONTENT)."""
    import ctypes
    from ctypes import wintypes
    from PIL import Image

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.GetWindowDC.argtypes = [wintypes.HWND]
    user32.GetWindowDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    user32.PrintWindow.restype = wintypes.BOOL

    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    gdi32.GetDIBits.argtypes = [
        wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
        ctypes.c_void_p, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
    ]
    gdi32.GetDIBits.restype = ctypes.c_int

    inner_hwnd = root.winfo_id()
    hwnd = user32.GetParent(inner_hwnd) or inner_hwnd
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    w = rect.right - rect.left
    h = rect.bottom - rect.top
    if w < 100 or h < 100:
        return None

    hwnd_dc = user32.GetWindowDC(hwnd)
    if not hwnd_dc:
        return None
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    hbm = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
    old_obj = gdi32.SelectObject(mem_dc, hbm)
    try:
        ok = user32.PrintWindow(hwnd, mem_dc, 2)
        if not ok:
            ok = user32.PrintWindow(hwnd, mem_dc, 0)
        if not ok:
            return None
        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = w
        bmi.biHeight = -h
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0
        buf = ctypes.create_string_buffer(w * h * 4)
        rows = gdi32.GetDIBits(mem_dc, hbm, 0, h, buf, ctypes.byref(bmi), 0)
        if rows != h:
            return None
        img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1).copy()
        ext = img.getextrema()
        if all(lo == hi for lo, hi in ext):
            return None
        return img
    finally:
        gdi32.SelectObject(mem_dc, old_obj)
        gdi32.DeleteObject(hbm)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hwnd_dc)


def _capturar_ventana_png(root, ruta_png):
    """Captura el contenido real renderizado de la ventana en Windows (PrintWindow con respaldo ImageGrab)."""
    import time
    root.update_idletasks()
    root.update()
    time.sleep(0.12)
    root.update()

    if sys.platform.startswith("win"):
        try:
            img = _capturar_win32_printwindow(root)
            if img is not None:
                img.save(ruta_png)
                return True
        except Exception as exc:
            print(f"[WARN] PrintWindow fallback para {ruta_png}: {exc}")

    try:
        from PIL import ImageGrab
        x = root.winfo_rootx()
        y = root.winfo_rooty()
        w = root.winfo_width()
        h = root.winfo_height()
        if w > 100 and h > 100:
            img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
            img.save(ruta_png)
            return True
    except Exception as exc:
        print(f"[WARN] No se pudo capturar {ruta_png}: {exc}")
    return False


def _ejecutar_smoke_test(capture_dir=None):
    """Prueba automatizada integral (flujos 00-AGENTE.md, cálculos, 50 líneas, permisos, temas y capturas)."""
    import tempfile
    import customtkinter as ctk
    from utils import licensing

    fd, tmp_db = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.remove(tmp_db)
    database.DB_NAME = tmp_db

    if capture_dir:
        os.makedirs(capture_dir, exist_ok=True)

    try:
        ctk.set_appearance_mode("Light")
        ctk.set_default_color_theme("blue")
        root = ctk.CTk()
        root.geometry("1366x768+0+0")
        app = InventarioApp(root)
        root.update_idletasks()
        root.update()

        # 1. Verificar estado inicial sin activar en LoginView embebido
        assert app._en_login is True
        lic0 = licensing.obtener_estado_licencia()
        assert lic0["estado"] == "SIN_ACTIVAR" and not lic0["permitido"]

        # 2. Activar local con catálogo realista (Estanco La 23)
        codigo, _vence = licensing.generar_codigo_activacion("Anual")
        ok_act, msg_act = licensing.activar_local_con_codigo(
            codigo=codigo,
            nombre_local="Estanco La 23",
            tipo_negocio="Estanco / Resto-bar",
            whatsapp_dueno="3005390069",
            admin_usuario="admin",
            admin_clave="1234",
            cargar_catalogo=True,
        )
        assert ok_act, f"Fallo activación: {msg_act}"
        database.crear_usuario("cajero", "1111", "Cajero", "Cajero Turno")

        # Captura Login (Día y Noche)
        app.login_view.refresh()
        root.update_idletasks()
        root.update()
        if capture_dir:
            _capturar_ventana_png(root, os.path.join(capture_dir, "01_login_light.png"))
            ctk.set_appearance_mode("Dark")
            root.update_idletasks()
            root.update()
            _capturar_ventana_png(root, os.path.join(capture_dir, "02_login_dark.png"))
            ctk.set_appearance_mode("Light")

        # 3. Verificar bloqueo por suspensión y reactivación
        licensing.guardar_licencia_manual("SUSPENDIDA", "Anual", "")
        assert not licensing.obtener_estado_licencia()["permitido"]
        licensing.guardar_licencia_manual("ACTIVA", "Anual", "")
        assert licensing.obtener_estado_licencia()["permitido"]

        # 4. Completar login (Admin) y sembrar datos de operación realistas para todas las vistas
        user = database.verificar_usuario("admin", "1234")
        assert user is not None
        app.completar_login(user)
        assert app._en_login is False
        app.aplicar_layout_responsivo(1366, 768)
        root.update_idletasks()
        root.update()

        # Sembrar turno abierto + 1 venta + 1 mesa ocupada + 1 fiado + 1 proveedor para vistas ricas
        database.abrir_turno_caja(user["id"], 100000.0)
        database.insertar_proveedor("Bavaria Distribuidora", "Carlos Ruiz", "3104567890", "ventas@bavaria.co", "Zona Industrial", "Entrega martes y viernes")
        prods_all = database.obtener_productos("")
        club = next(p for p in prods_all if p[1] == "CER-CLB-330")
        agua = next(p for p in prods_all if p[1] == "BEB-AGU-600")
        coca = next(p for p in prods_all if p[1] == "BEB-COC-15")
        database.procesar_venta_carrito(
            [{"id": club[0], "codigo": club[1], "nombre": club[2], "precio": 6500.0, "cantidad": 2, "nota": ""}],
            metodo_pago="Efectivo", monto_recibido=20000.0, cambio=7000.0, usuario_id=user["id"]
        )
        database.procesar_venta_carrito(
            [{"id": coca[0], "codigo": coca[1], "nombre": coca[2], "precio": 9000.0, "cantidad": 2, "nota": ""}],
            metodo_pago="Fiado", cliente_nombre="Don Carlos", cliente_telefono="3115556677", usuario_id=user["id"]
        )
        mesas = database.obtener_mesas()
        database.abrir_mesa(mesas[0]["id"], cliente_nombre="Mesa Cumpleaños", mesero="Admin")
        database.agregar_item_mesa(mesas[0]["id"], club[0], club[1], club[2], 6500.0, 4, "Bien frías")

        # 5. Prueba exacta de aceptación 00-AGENTE.md: 2 x $6.500 + $3.500 + $9.000 = $25.500
        app.pos_controller.invalidar_cache_catalogo()
        app.notebook.set(" 🛒 Venta Rápida ")
        app.on_tab_changed()
        pos = app.pos_controller
        pos._agregar_rapido_click(club[0], club[1], club[2], 6500.0, club[11], club[3], club[10])
        pos._agregar_rapido_click(club[0], club[1], club[2], 6500.0, club[11], club[3], club[10])
        pos._agregar_rapido_click(agua[0], agua[1], agua[2], 3500.0, agua[11], agua[3], agua[10])
        pos._agregar_rapido_click(coca[0], coca[1], coca[2], 9000.0, coca[11], coca[3], coca[10])
        tot_25500 = pos.pos_actualizar_tabla_carrito()
        assert abs(tot_25500 - 25500.0) < 0.01, f"Esperado 25500, obtenido {tot_25500}"
        assert pos.lbl_total_pos.cget("text") == "$25.500"
        root.update_idletasks()
        root.update()

        if capture_dir:
            _capturar_ventana_png(root, os.path.join(capture_dir, "03_venta_rapida_light_1366.png"))

        # Confirmar que cambiar el tema NO reinicia la venta!
        app.alternar_tema_rapido()
        root.update_idletasks()
        root.update()
        assert len(app.carrito) == 3 and abs(pos.pos_actualizar_tabla_carrito() - 25500.0) < 0.01
        if capture_dir:
            _capturar_ventana_png(root, os.path.join(capture_dir, "04_venta_rapida_dark_1366.png"))
        app.alternar_tema_rapido()
        root.update_idletasks()
        root.update()

        # Quitar 1 cerveza -> verificar $19.000
        pos._ajustar_item_por_indice(0, -1)
        tot_19000 = pos.pos_actualizar_tabla_carrito()
        assert abs(tot_19000 - 19000.0) < 0.01, f"Esperado 19000, obtenido {tot_19000}"
        assert pos.lbl_total_pos.cget("text") == "$19.000"

        # Probar modo compacto (1024x640) con carrito activo visible
        root.geometry("1024x640+0+0")
        app.aplicar_layout_responsivo(1024, 640)
        assert app._sidebar_compact is True
        root.update_idletasks()
        root.update()
        if capture_dir:
            _capturar_ventana_png(root, os.path.join(capture_dir, "13_venta_rapida_compact_1024.png"))
        root.geometry("1366x768+0+0")
        app.aplicar_layout_responsivo(1366, 768)
        root.update_idletasks()
        root.update()

        # Probar cliente desplegable, acordeón exclusivo con propina +10%, métodos de pago y vista tabla
        pos._alternar_panel_cliente()
        assert pos._cliente_expandido is True
        root.update_idletasks()
        root.update()
        if capture_dir:
            _capturar_ventana_png(root, os.path.join(capture_dir, "15_venta_rapida_cliente_abierto.png"))
        pos._alternar_ajuste("propina")
        assert pos._cliente_expandido is False and pos._panel_ajuste_activo == "propina"
        pos.aplicar_propina_10()
        pos._limpiar_ajuste_activo()
        for mp in ("Datáfono", "Transferencia", "Nequi", "Daviplata", "Mixto", "Fiado", "Efectivo"):
            pos._seleccionar_metodo_pago(mp)
        pos.alternar_vista()
        pos.alternar_vista()

        # Benchmark real de navegación entre categorías (pool reutilizable, cero destroy)
        import time as _time
        pos._seleccionar_categoria("Todas")
        root.update_idletasks()
        pool_n = len(pos._card_pool)
        t_bench = _time.perf_counter()
        for cat_b in ("Cervezas", "Todas", "Populares", "Cervezas", "Populares"):
            pos._seleccionar_categoria(cat_b)
            root.update_idletasks()
        dt_cat_ms = ((_time.perf_counter() - t_bench) / 5.0) * 1000.0
        assert len(pos._card_pool) == pool_n, "El pool no debe recrear tarjetas al navegar categorías"
        print(f"BENCH_CAT_SWITCH_AVG_MS={dt_cat_ms:.1f} (pool={pool_n})")

        # Prueba de estrés: 50 líneas distintas en el carrito sin fallo + captura con scroll activo
        app.carrito = [
            {"id": club[0], "codigo": f"REF-{i:02d}", "nombre": f"Producto prueba largo #{i} edición especial 750ml", "precio": 1000.0, "cantidad": 1, "nota": f"Nota {i}", "imagen_ruta": "", "categoria": "Cervezas", "es_combo": 0}
            for i in range(50)
        ]
        assert abs(pos.pos_actualizar_tabla_carrito() - 50000.0) < 0.01
        root.update_idletasks()
        root.update()
        if capture_dir:
            _capturar_ventana_png(root, os.path.join(capture_dir, "16_venta_rapida_carrito_scroll.png"))
        app.carrito = []
        pos.pos_actualizar_tabla_carrito()

        # Recorrer TODAS las vistas y capturar screenshots reales
        capturas_tabs = {
            " 🍻 Mesas y Barra ": "05_mesas_light.png",
            " 💰 Caja y Turnos ": "06_caja_light.png",
            " 📓 Créditos ": "07_creditos_light.png",
            " 📦 Inventario ": "08_inventario_light.png",
            " 📊 Historial ": "09_historial_light.png",
            " 🚚 Proveedores ": "10_proveedores_light.png",
            " 📈 Analíticas ": "11_analiticas_light.png",
        }
        for tab_name in app.tabs_orden:
            app.notebook.set(tab_name)
            app.on_tab_changed()
            if tab_name == " 🍻 Mesas y Barra " and mesas:
                app.mesas_controller.seleccionar_mesa(mesas[0]["id"])
            root.update_idletasks()
            root.update()
            if capture_dir and tab_name in capturas_tabs:
                _capturar_ventana_png(root, os.path.join(capture_dir, capturas_tabs[tab_name]))

        if capture_dir:
            app.alternar_tema_rapido()
            capturas_tabs_dark = {
                " 🍻 Mesas y Barra ": "05_mesas_dark.png",
                " 💰 Caja y Turnos ": "06_caja_dark.png",
                " 📓 Créditos ": "07_creditos_dark.png",
                " 📦 Inventario ": "14_inventario_dark.png",
                " 📊 Historial ": "09_historial_dark.png",
                " 🚚 Proveedores ": "10_proveedores_dark.png",
                " 📈 Analíticas ": "12_analiticas_dark.png",
            }
            for tab_name, fname in capturas_tabs_dark.items():
                app.notebook.set(tab_name)
                app.on_tab_changed()
                if tab_name == " 🍻 Mesas y Barra " and mesas:
                    app.mesas_controller.seleccionar_mesa(mesas[0]["id"])
                root.update_idletasks()
                root.update()
                _capturar_ventana_png(root, os.path.join(capture_dir, fname))
            app.alternar_tema_rapido()

        # Verificar transición responsivo ancho 1440px (sidebar expandida)
        app.aplicar_layout_responsivo(1440, 820)
        assert app._sidebar_compact is False

        # Probar rol restringido Cajero (oculta Ajustes y tarjeta Utilidad)
        user_caj = database.verificar_usuario("cajero", "1111")
        app.completar_login(user_caj)
        assert app.es_admin() is False
        root.update_idletasks()
        root.update()

        # Volver al Login limpiamente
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
        if "--capture-screenshots" in sys.argv:
            idx = sys.argv.index("--capture-screenshots")
            out_dir = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "screenshots_out"
            _ejecutar_smoke_test(capture_dir=out_dir)
            sys.exit(0)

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
