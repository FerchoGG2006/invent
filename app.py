"""
Sistema POS Estanco & Resto-Bar - Punto de Entrada Principal
Orquesta los módulos de UI, control de roles antifraude y delega a utils/ y modules/.
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import database
import os
import sys
import shutil

from utils.network import verificar_conexion_async
from utils.fiscal import obtener_label_id_fiscal
from utils import updater
from modules import config as config_module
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
        self.root.withdraw()  # Ocultar inmediatamente para evitar parpadeos
        self.root.geometry("1280x780")
        self.root.minsize(1100, 680)
        self.root.configure(fg_color=("#F8FAFC", "#0F172A"))

        # Verificar y migrar datos de versiones anteriores antes de inicializar la base de datos
        self.verificar_y_migrar_datos()

        database.init_db()
        self.config = database.obtener_configuracion()

        import customtkinter as ctk
        if self.config and self.config.get("tema"):
            ctk.set_appearance_mode(self.config["tema"])
        else:
            ctk.set_appearance_mode("System")

        self.carrito = []
        self.selected_cost_price = 0.0
        self.selected_sell_price = 0.0
        self.imagen_ruta_form = ""
        self.current_user = None
        self.usuario_actual_id = None

        self.crear_interfaz()
        self.cargar_datos()
        self.pos_actualizar_alertas_pestaña()

        cant_usuarios = database.obtener_cantidad_usuarios()
        if not self.config or cant_usuarios == 0:
            self.root.after(100, self.mostrar_configuracion_inicial)
        else:
            self.actualizar_titulo_ventana()
            self.mostrar_splash(self.config)

        # Buscar actualizaciones y mensajes globales en segundo plano
        updater.buscar_actualizaciones(self)

        # Iniciar sincronización en la nube en segundo plano (solo si el usuario la configuró)
        from utils import sync
        sync.iniciar_hilo_sincronizacion(self)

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
        empresa = self.config["nombre_empresa"] if self.config else "Sistema POS"
        if self.current_user:
            nom = self.current_user.get("nombre") or self.current_user.get("usuario")
            rol = self.current_user.get("rol", "")
            self.root.title(f"{empresa}  |  👤 {nom} ({rol})  •  POS Estanco & Resto-Bar")
        else:
            self.root.title(f"{empresa}  •  POS Estanco & Resto-Bar")

    def aplicar_permisos_rol(self):
        self.actualizar_titulo_ventana()
        if hasattr(self, "inventario_controller"):
            self.inventario_controller.aplicar_permisos_rol()
        if hasattr(self, "reportes_controller"):
            self.reportes_controller.aplicar_permisos_rol()
        if hasattr(self, "caja_controller"):
            self.caja_controller.verificar_estado()
        # Aterrizar en Punto de Venta al iniciar sesión
        try:
            self.notebook.set(" 🛒 Punto de Venta ")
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
        if getattr(sys, 'frozen', False):
            appdata = os.environ.get('APPDATA')
            base_dir = os.path.join(appdata, "InventarioPOS") if appdata else os.path.dirname(sys.executable)
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
        img_dir = os.path.join(base_dir, "imagenes_productos")
        os.makedirs(img_dir, exist_ok=True)
        return img_dir

    def verificar_y_migrar_datos(self):
        """Detecta instalaciones previas al correr como ejecutable y migra datos sin pérdida."""
        if not getattr(sys, 'frozen', False):
            return

        db_dest_path = database.DB_NAME
        if os.path.exists(db_dest_path):
            return

        exe_dir = os.path.dirname(sys.executable)
        cwd_dir = os.getcwd()
        posibles_rutas_db = [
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

        resp = messagebox.askyesno(
            "Importar Datos de Versión Anterior",
            "Detectamos que esta es una instalación nueva del sistema.\n\n"
            "¿Deseas importar una base de datos de una instalación anterior?",
            parent=self.root,
        )
        if not resp:
            return

        ruta_seleccionada = filedialog.askopenfilename(
            title="Selecciona el archivo de base de datos (.db)",
            filetypes=[("Base de Datos SQLite", "*.db")],
            parent=self.root,
        )
        if ruta_seleccionada:
            try:
                os.makedirs(os.path.dirname(db_dest_path), exist_ok=True)
                shutil.copy2(ruta_seleccionada, db_dest_path)
                dir_imagenes_origen = os.path.join(os.path.dirname(ruta_seleccionada), "imagenes_productos")
                if os.path.exists(dir_imagenes_origen):
                    dir_imagenes_dest = self.obtener_ruta_imagenes()
                    for item in os.listdir(dir_imagenes_origen):
                        src_item = os.path.join(dir_imagenes_origen, item)
                        dst_item = os.path.join(dir_imagenes_dest, item)
                        if os.path.isdir(src_item):
                            shutil.copytree(src_item, dst_item, dirs_exist_ok=True)
                        else:
                            shutil.copy2(src_item, dst_item)
                messagebox.showinfo("Importación Exitosa", "¡Tus datos han sido importados con éxito!", parent=self.root)
            except Exception as e:
                messagebox.showerror("Error de Importación", f"No se pudieron importar los datos:\n{str(e)}", parent=self.root)

    def verificar_conexion_async(self):
        def on_result(conectado):
            self.root.after(0, lambda: self.actualizar_indicador_conexion(conectado))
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
    # INTERFAZ PRINCIPAL (FRAMEWORK DE PESTAÑAS)
    # ==========================================
    def crear_interfaz(self):
        style = ttk.Style()
        style.theme_use("clam")
        self.actualizar_estilos_treeview()

        import customtkinter as ctk
        self.notebook = ctk.CTkTabview(
            self.root,
            command=self.on_tab_changed,
            segmented_button_selected_color="#4F46E5",
            segmented_button_unselected_color=("#E2E8F0", "#334155"),
            segmented_button_selected_hover_color="#4338CA",
            segmented_button_unselected_hover_color=("#CBD5E1", "#475569"),
            text_color=("#1E293B", "#F8FAFC"),
        )
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.tabs_orden = [
            " 🛒 Punto de Venta ",
            " 🍻 Mesas y Barra ",
            " 💰 Caja y Turnos ",
            " 📓 Créditos ",
            " 📦 Inventario ",
            " 📊 Historial de Ventas ",
            " 🚚 Proveedores ",
            " 📈 Analíticas ",
        ]
        for tab_name in self.tabs_orden:
            self.notebook.add(tab_name)

        self.tab_pos = self.notebook.tab(" 🛒 Punto de Venta ")
        self.tab_mesas = self.notebook.tab(" 🍻 Mesas y Barra ")
        self.tab_caja = self.notebook.tab(" 💰 Caja y Turnos ")
        self.tab_creditos = self.notebook.tab(" 📓 Créditos ")
        self.tab_inventario = self.notebook.tab(" 📦 Inventario ")
        self.tab_reportes = self.notebook.tab(" 📊 Historial de Ventas ")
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
        self.root.after(2000, self.verificar_stock_bajo_inicio)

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
            selected_bg, selected_fg = "#E0E7FF", "#312E81"

        style.configure("Treeview", background=bg_color, foreground=fg_color, fieldbackground=bg_color, font=("Segoe UI", 10), rowheight=30)
        style.configure("Treeview.Heading", background=heading_bg, foreground=heading_fg, font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[('selected', selected_bg)], foreground=[('selected', selected_fg)])

    def verificar_stock_bajo_inicio(self):
        if not self.current_user:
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
            if 0 <= indice < len(self.tabs_orden):
                try:
                    self.notebook.set(self.tabs_orden[indice])
                    self.on_tab_changed()
                except ValueError:
                    pass

        for idx in range(len(self.tabs_orden)):
            self.root.bind(f"<F{idx + 1}>", lambda e, i=idx: cambiar_tab(i))

        def atajo_cobrar(_e):
            tab_activa = self.notebook.get().strip()
            if tab_activa == "🛒 Punto de Venta":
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
            self.notebook.set(" 🛒 Punto de Venta ")
            return

        if tab_activa == "📦 Inventario":
            self.inventario_controller.cargar_datos(self.inventario_controller.entry_buscar.get())
        elif tab_activa == "🛒 Punto de Venta":
            self.pos_controller.actualizar_categorias_rapidas()
            self.pos_controller.pos_actualizar_lista_productos(self.pos_controller.entry_busca_pos.get())
            self.pos_controller.pos_actualizar_tabla_carrito()
            self.verificar_conexion_async()
        elif tab_activa == "🍻 Mesas y Barra":
            self.mesas_controller.refrescar_todo()
        elif tab_activa == "📓 Créditos":
            self.creditos_controller.cargar_datos()
        elif tab_activa == "📊 Historial de Ventas":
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
            initialfile=f"respaldo_pos_{nombre_negocio}.db",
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
            "⚠️ ATENCIÓN: Reiniciar Sistema",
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
                self.root.title("POS Estanco & Resto-Bar")

            img_dir = self.obtener_ruta_imagenes()
            if os.path.exists(img_dir):
                shutil.rmtree(img_dir)
                os.makedirs(img_dir, exist_ok=True)

            messagebox.showinfo("Sistema Reiniciado", "El sistema ha sido vaciado con éxito.")

            if borrar_config:
                self.root.withdraw()
                self.mostrar_configuracion_inicial()
            else:
                self.cargar_datos()
                if hasattr(self, "mesas_controller"):
                    self.mesas_controller.refrescar_todo()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo reiniciar el sistema:\n{str(e)}")


if __name__ == "__main__":
    from utils import updater
    if updater.aplicar_actualizacion_pendiente():
        sys.exit(0)

    import customtkinter as ctk
    ctk.set_appearance_mode("Light")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    app = InventarioApp(root)
    root.mainloop()
