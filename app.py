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
from utils.branding import APP_NAME, APP_TAGLINE, BRAND_DARK, BRAND_GOLD, aplicar_icono_ventana, cargar_logo_ctk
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


class InventarioApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)

        # Tamaño adaptativo para que nunca se corte con la barra de tareas en portátiles
        self.root.update_idletasks()
        sw = max(1024, self.root.winfo_screenwidth())
        sh = max(660, self.root.winfo_screenheight())
        w = min(1260, sw - 60)
        h = min(740, sh - 80)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 12)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(1024, 620)
        self.root.configure(fg_color=("#F3F7FA", "#0F172A"))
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
        if hasattr(self, "btn_tema_rapido"):
            modo_real = ctk.get_appearance_mode()
            self.btn_tema_rapido.configure(text="☀️ Claro" if modo_real == "Dark" else "🌙 Noche")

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
        if self.current_user:
            nom = self.current_user.get("nombre") or self.current_user.get("usuario")
            rol = self.current_user.get("rol", "")
            self.root.title(f"{APP_NAME}  •  {empresa}  |  {nom} ({rol})")
            if hasattr(self, "lbl_header_usuario"):
                self.lbl_header_usuario.configure(text=f"👤 {nom} ({rol})")
        else:
            self.root.title(f"{APP_NAME}  •  {empresa}")
            if hasattr(self, "lbl_header_usuario"):
                self.lbl_header_usuario.configure(text="")
        if hasattr(self, "lbl_header_empresa"):
            self.lbl_header_empresa.configure(text=f"  •  {empresa}")

    def alternar_tema_rapido(self):
        import customtkinter as ctk
        actual = ctk.get_appearance_mode()
        nuevo = "Light" if actual == "Dark" else "Dark"
        ctk.set_appearance_mode(nuevo)
        self.actualizar_estilos_treeview()
        if hasattr(self, "btn_tema_rapido"):
            self.btn_tema_rapido.configure(text="☀️ Claro" if nuevo == "Dark" else "🌙 Noche")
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
                self.btn_header_ajustes.pack(side=tk.RIGHT, padx=4, pady=8, before=self.lbl_header_usuario)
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
                self.lbl_conexion_pos.configure(text="🟢 En línea", text_color="#10B981")
            else:
                self.lbl_conexion_pos.configure(text="🔴 Sin red (Local OK)", text_color="#F59E0B")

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
    # INTERFAZ PRINCIPAL (BARRA MARCA + PESTAÑAS)
    # ==========================================
    def crear_interfaz(self):
        style = ttk.Style()
        style.theme_use("clam")
        self.actualizar_estilos_treeview()

        import customtkinter as ctk
        from utils import theme as T

        # Contenedor del espacio de trabajo (se muestra tras iniciar sesión)
        self.workspace_frame = ctk.CTkFrame(self.root, fg_color=T.CANVAS_BG, corner_radius=0)

        # Barra superior de marca Ronda (elegante, compacta, 44px)
        topbar = ctk.CTkFrame(self.workspace_frame, fg_color=BRAND_DARK, corner_radius=0, height=44)
        topbar.pack(fill=tk.X)
        topbar.pack_propagate(False)

        self._logo_header_img = cargar_logo_ctk((28, 28))
        if self._logo_header_img:
            ctk.CTkLabel(topbar, text="", image=self._logo_header_img).pack(side=tk.LEFT, padx=(14, 6), pady=6)

        ctk.CTkLabel(topbar, text=APP_NAME.upper(), font=("Segoe UI", 14, "bold"), text_color=BRAND_GOLD).pack(side=tk.LEFT, pady=6)

        emp_txt = f"  •  {self.config['nombre_empresa']}" if self.config else ""
        self.lbl_header_empresa = ctk.CTkLabel(topbar, text=emp_txt, font=("Segoe UI", 12, "bold"), text_color="#E2E8F0")
        self.lbl_header_empresa.pack(side=tk.LEFT, pady=6)

        ctk.CTkButton(
            topbar, text="Salir", width=62, height=26, corner_radius=6,
            fg_color="#1B212C", hover_color="#991B1B", text_color="#E2E8F0", font=("Segoe UI", 10, "bold"),
            command=self.cerrar_sesion
        ).pack(side=tk.RIGHT, padx=(4, 14), pady=8)

        modo_init = ctk.get_appearance_mode()
        self.btn_tema_rapido = ctk.CTkButton(
            topbar, text="☀️ Claro" if modo_init == "Dark" else "🌙 Noche", width=76, height=26, corner_radius=6,
            fg_color="#1B212C", hover_color="#2A3446", text_color="#E2E8F0", font=("Segoe UI", 10, "bold"),
            command=self.alternar_tema_rapido
        )
        self.btn_tema_rapido.pack(side=tk.RIGHT, padx=4, pady=8)

        self.btn_header_ajustes = ctk.CTkButton(
            topbar, text="⚙️ Ajustes", width=80, height=26, corner_radius=6,
            fg_color="#1B212C", hover_color="#2A3446", text_color="#E2E8F0", font=("Segoe UI", 10, "bold"),
            command=self.mostrar_editar_configuracion
        )

        self.lbl_header_usuario = ctk.CTkLabel(topbar, text="", font=("Segoe UI", 10, "bold"), text_color="#94A3B8")
        self.lbl_header_usuario.pack(side=tk.RIGHT, padx=10, pady=6)

        self.notebook = ctk.CTkTabview(
            self.workspace_frame,
            command=self.on_tab_changed,
            fg_color=T.CANVAS_BG,
            segmented_button_fg_color=("#E2E8F0", "#161E2C"),
            segmented_button_selected_color=("#FFFFFF", "#243044"),
            segmented_button_selected_hover_color=("#FFFFFF", "#2D3B52"),
            segmented_button_unselected_color=("#E2E8F0", "#161E2C"),
            segmented_button_unselected_hover_color=("#CBD5E1", "#1E293B"),
            text_color=("#0F172A", "#F8FAFC"),
            corner_radius=0,
        )
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=(4, 6))

        self.tabs_orden = [
            " 🛒 Venta Rápida ",
            " 🍻 Mesas y Barra ",
            " 💰 Caja y Turnos ",
            " 📓 Créditos ",
            " 📦 Inventario ",
            " 📊 Historial ",
            " 🚚 Proveedores ",
            " 📈 Analíticas ",
        ]
        for tab_name in self.tabs_orden:
            self.notebook.add(tab_name)

        self.tab_pos = self.notebook.tab(" 🛒 Venta Rápida ")
        self.tab_mesas = self.notebook.tab(" 🍻 Mesas y Barra ")
        self.tab_caja = self.notebook.tab(" 💰 Caja y Turnos ")
        self.tab_creditos = self.notebook.tab(" 📓 Créditos ")
        self.tab_inventario = self.notebook.tab(" 📦 Inventario ")
        self.tab_reportes = self.notebook.tab(" 📊 Historial ")
        self.tab_proveedores = self.notebook.tab(" 🚚 Proveedores ")
        self.tab_analiticas = self.notebook.tab(" 📈 Analíticas ")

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
            bg_color, fg_color = "#1E293B", "#F8FAFC"
            heading_bg, heading_fg = "#0F172A", "#F8FAFC"
            selected_bg, selected_fg = "#334155", "#FFFFFF"
        else:
            bg_color, fg_color = "#FFFFFF", "#0F172A"
            heading_bg, heading_fg = "#F1F5F9", "#334155"
            selected_bg, selected_fg = "#FEF3C7", "#78350F"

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
    # ATAJOS DE TECLADO GLOBALES (F1..F8 y F12 Cobrar)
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
            self.root.bind(f"<F{idx + 1}>", lambda e, i=idx: cambiar_tab(i))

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

