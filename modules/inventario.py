"""
Módulo de Inventario adaptado a Estanco / Resto-bar:
- Combos con cantidades personalizadas y cálculo automático de costo real
- Gestión de Categorías (CRUD)
- Carga rápida de Plantilla Estanco / Resto-bar e Importación masiva desde CSV
- Kardex de movimientos, Mermas y Etiquetas de código de barras
- Control de permisos: oculta costos/márgenes y bloquea edición a Cajeros/Meseros
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import customtkinter as ctk
import database
import os
import shutil
from utils import theme as T


UNIDADES_BAR = [
    "Unidad", "Botella", "Media", "Canasta", "Six-Pack",
    "Trago/Shot", "Porción", "Combo", "Caja", "Litro", "Kg"
]


def rc(color_val):
    if isinstance(color_val, tuple):
        try:
            return color_val[1] if ctk.get_appearance_mode() == "Dark" else color_val[0]
        except Exception:
            return color_val[0]
    return color_val


class InventarioTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_inventario
        self.inputs = {}
        self.construir_tab()

    def _es_admin(self):
        return self.app.es_admin() if hasattr(self.app, "es_admin") else True

    def construir_tab(self):
        # Panel Izquierdo (Formulario)
        self.frame_form = ctk.CTkScrollableFrame(
            self.tab, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, width=335, corner_radius=12
        )
        self.frame_form.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 8), pady=10)

        ctk.CTkLabel(self.frame_form, text="REGISTRAR PRODUCTO", font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=(10, 4))

        grid_inputs = ctk.CTkFrame(self.frame_form, fg_color="transparent")
        grid_inputs.pack(fill=tk.X, padx=10, pady=(4, 4))
        grid_inputs.columnconfigure(0, weight=1)
        grid_inputs.columnconfigure(1, weight=1)

        campos = [
            ("Referencia / Código *", "codigo", 0, 0),
            ("Nombre *", "nombre", 0, 1),
            ("Categoría", "categoria", 1, 0),
            ("Proveedor", "proveedor_id", 1, 1),
            ("Precio Costo ($)", "costo", 2, 0),
            ("Precio Venta ($) *", "venta", 2, 1),
            ("Stock Inicial", "stock", 3, 0),
            ("Stock Mínimo", "min_stock", 3, 1),
            ("Presentación", "unidad_medida", 4, 0),
        ]

        self.inputs = {}
        for label_text, key, row, col in campos:
            cell = ctk.CTkFrame(grid_inputs, fg_color="transparent")
            cell.grid(row=row, column=col, padx=4, pady=3, sticky="nsew")
            ctk.CTkLabel(cell, text=label_text, font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(0, 1))

            if key in ["categoria", "proveedor_id", "unidad_medida"]:
                st = "normal" if key == "categoria" else "readonly"
                combo = ctk.CTkComboBox(cell, font=("Segoe UI", 10), height=30, corner_radius=5, state=st)
                combo.pack(fill=tk.X, pady=1)
                self.inputs[key] = combo
            else:
                entry = ctk.CTkEntry(
                    cell, font=("Segoe UI", 10), fg_color=("#F8FAFC", "#0F172A"),
                    text_color=("#0F172A", "#F8FAFC"), border_color=("#D1D5DB", "#475569"), height=30, corner_radius=5
                )
                entry.pack(fill=tk.X, pady=1)
                self.inputs[key] = entry

        # Botón rápido de gestionar categorías en (4, 1)
        cell_cat_btn = ctk.CTkFrame(grid_inputs, fg_color="transparent")
        cell_cat_btn.grid(row=4, column=1, padx=4, pady=3, sticky="nsew")
        ctk.CTkLabel(cell_cat_btn, text="Categorías", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(0, 1))
        ctk.CTkButton(
            cell_cat_btn, text="📂 Gestionar", height=30, corner_radius=5,
            fg_color=("#E2E8F0", "#334155"), hover_color=("#CBD5E1", "#475569"),
            text_color=("#0F172A", "#F8FAFC"), font=("Segoe UI", 10, "bold"),
            command=self.modal_categorias
        ).pack(fill=tk.X, pady=1)

        self.inputs["min_stock"].insert(0, "6")
        self.inputs["unidad_medida"].configure(values=UNIDADES_BAR)
        self.inputs["unidad_medida"].set("Unidad")
        self.inputs["categoria"].set("Seleccionar...")
        self.inputs["proveedor_id"].set("Seleccionar...")
        self.actualizar_combos()

        # Imagen
        ctk.CTkLabel(self.frame_form, text="Imagen del Producto", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, padx=14, pady=(5, 1))
        frame_img_sel = ctk.CTkFrame(self.frame_form, fg_color="transparent")
        frame_img_sel.pack(fill=tk.X, padx=14, pady=2)

        self.btn_select_img = ctk.CTkButton(
            frame_img_sel, text="Seleccionar Foto", font=("Segoe UI", 10, "bold"),
            fg_color=("#E5E7EB", "#334155"), hover_color=("#D1D5DB", "#475569"),
            text_color=("#1F2937", "#F8FAFC"), height=28, width=115, corner_radius=5, command=self.pos_seleccionar_imagen
        )
        self.btn_select_img.pack(side=tk.LEFT)

        self.lbl_img_path = ctk.CTkLabel(frame_img_sel, text="Sin foto", font=("Segoe UI", 10), text_color="#94A3B8", anchor=tk.W)
        self.lbl_img_path.pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)

        frame_form_img_container = ctk.CTkFrame(self.frame_form, fg_color=("#F8FAFC", "#0F172A"), border_color=("#D1D5DB", "#475569"), border_width=1, height=78, corner_radius=6)
        frame_form_img_container.pack(pady=4, padx=14, fill=tk.X)
        frame_form_img_container.pack_propagate(False)
        self.lbl_img_preview = tk.Label(frame_form_img_container, text="Sin vista previa", font=("Segoe UI", 9, "italic"), bg="#F8FAFC", fg="#94A3B8", compound="center")
        self.lbl_img_preview.pack(expand=True, fill=tk.BOTH)

        self.btn_guardar = ctk.CTkButton(
            self.frame_form, text="Guardar Producto", font=("Segoe UI", 11, "bold"),
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=38, corner_radius=9, command=self.guardar_producto
        )
        self.btn_guardar.pack(fill=tk.X, padx=14, pady=(6, 4))

        self.btn_combo = ctk.CTkButton(
            self.frame_form, text="Crear Combo / Cubeta", font=("Segoe UI", 10, "bold"),
            fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, height=34, corner_radius=8, command=self.modal_nuevo_combo
        )
        self.btn_combo.pack(fill=tk.X, padx=14, pady=(2, 6))

        # Herramientas rápidas de carga masiva (neutras limpias)
        frame_tools = ctk.CTkFrame(self.frame_form, fg_color="transparent")
        frame_tools.pack(fill=tk.X, padx=14, pady=(4, 10))
        self.btn_plantilla = ctk.CTkButton(
            frame_tools, text="Plantilla Bar", font=("Segoe UI", 10, "bold"),
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, height=30, corner_radius=7,
            command=self.cargar_plantilla_bar
        )
        self.btn_plantilla.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))

        self.btn_import_csv = ctk.CTkButton(
            frame_tools, text="Importar CSV", font=("Segoe UI", 10, "bold"),
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, height=30, corner_radius=7,
            command=self.importar_csv
        )
        self.btn_import_csv.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(3, 0))

        # Panel Derecho (Tabla y Buscador)
        self.frame_grid = ctk.CTkFrame(self.tab, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
        self.frame_grid.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(4, 10), pady=10)

        frame_busca = ctk.CTkFrame(self.frame_grid, fg_color="transparent")
        frame_busca.pack(fill=tk.X, padx=14, pady=(12, 8))
        ctk.CTkLabel(frame_busca, text="Buscar:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT, padx=(2, 8))

        self.entry_buscar = ctk.CTkEntry(
            frame_busca, font=("Segoe UI", 10), fg_color=T.SURFACE_SUBTLE,
            text_color=T.TEXT_PRIMARY, border_color=T.BORDER_STRONG, height=34, corner_radius=8,
            placeholder_text="Nombre, código o categoría..."
        )
        self.entry_buscar.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.entry_buscar.bind("<KeyRelease>", lambda e: self.cargar_datos(self.entry_buscar.get()))

        self.btn_eliminar = ctk.CTkButton(frame_busca, text="Eliminar", font=("Segoe UI", 10, "bold"), fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT, height=34, width=78, corner_radius=8, command=self.eliminar_producto)
        self.btn_eliminar.pack(side=tk.RIGHT, padx=3)

        self.btn_merma = ctk.CTkButton(frame_busca, text="Merma", font=("Segoe UI", 10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, height=34, width=68, corner_radius=8, command=self.registrar_merma)
        self.btn_merma.pack(side=tk.RIGHT, padx=3)

        self.btn_kardex = ctk.CTkButton(frame_busca, text="Kardex", font=("Segoe UI", 10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, height=34, width=74, corner_radius=8, command=self.mostrar_kardex_seleccionado)
        self.btn_kardex.pack(side=tk.RIGHT, padx=3)

        self.btn_etiqueta = ctk.CTkButton(frame_busca, text="Etiqueta", font=("Segoe UI", 10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, height=34, width=78, corner_radius=8, command=self.imprimir_etiqueta)
        self.btn_etiqueta.pack(side=tk.RIGHT, padx=3)

        # Botones laterales de ajuste rápido
        frame_botones = ctk.CTkFrame(self.frame_grid, fg_color="transparent")
        frame_botones.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 12), pady=(0, 12))

        self.btn_mas = ctk.CTkButton(frame_botones, text="+", font=("Segoe UI", 14, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, width=42, height=40, corner_radius=8, command=lambda: self.ajustar_stock(1))
        self.btn_mas.pack(pady=4)

        self.btn_menos = ctk.CTkButton(frame_botones, text="-", font=("Segoe UI", 14, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, width=42, height=40, corner_radius=8, command=lambda: self.ajustar_stock(-1))
        self.btn_menos.pack(pady=4)

        ctk.CTkLabel(frame_botones, text="Foto:", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(pady=(12, 2))
        frame_inv_img_container = ctk.CTkFrame(frame_botones, fg_color=("#FFFFFF", "#1E293B"), border_color=("#D1D5DB", "#475569"), border_width=1, width=110, height=110, corner_radius=6)
        frame_inv_img_container.pack(pady=2)
        frame_inv_img_container.pack_propagate(False)
        self.lbl_inv_foto_preview = tk.Label(frame_inv_img_container, text="Sin foto", font=("Segoe UI", 9, "italic"), bg="#FFFFFF", fg="#94A3B8", compound="center")
        self.lbl_inv_foto_preview.pack(expand=True, fill=tk.BOTH)

        # Tabla
        frame_tabla = ctk.CTkFrame(self.frame_grid, fg_color="transparent")
        frame_tabla.pack(fill=tk.BOTH, expand=True, side=tk.LEFT, padx=(14, 0), pady=(0, 14))

        self.columnas_todas = ("id", "codigo", "nombre", "categoria", "costo", "venta", "margen", "stock", "min_stock", "unidad")
        self.columnas_cajero = ("id", "codigo", "nombre", "categoria", "venta", "stock", "min_stock", "unidad")
        self.tabla = ttk.Treeview(frame_tabla, columns=self.columnas_todas, show="headings")

        headers = [
            ("ID", 35), ("Ref", 80), ("Nombre", 175), ("Categoría", 100),
            ("Costo", 68), ("Venta", 68), ("Margen %", 68), ("Stock", 55), ("Mín", 45), ("Unidad", 65)
        ]
        for col, (texto, ancho) in zip(self.columnas_todas, headers):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, anchor=tk.CENTER if col not in ["nombre"] else tk.W)

        scroll_y = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll_y.set)
        self.tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)

        self.tabla.tag_configure("alerta", background="#FEF2F2", foreground="#991B1B")
        self.tabla.tag_configure("combo", background="#ECFDF5", foreground="#065F46")

        self.tabla.bind("<<TreeviewSelect>>", self.inv_on_producto_select)
        self.tabla.bind("<Double-1>", self.inv_on_double_click)

        for entry in self.inputs.values():
            if not isinstance(entry, ctk.CTkComboBox):
                entry.bind("<Return>", lambda e: self.guardar_producto())

    def aplicar_permisos_rol(self):
        """Oculta costos/márgenes y restringe modificaciones si el usuario es Cajero/Mesero."""
        es_admin = self._es_admin()
        self.tabla.configure(displaycolumns=self.columnas_todas if es_admin else self.columnas_cajero)

        estado = tk.NORMAL if es_admin else tk.DISABLED
        for btn in (self.btn_guardar, self.btn_combo, self.btn_plantilla, self.btn_import_csv,
                    self.btn_eliminar, self.btn_merma, self.btn_mas, self.btn_menos):
            btn.configure(state=estado)

        if es_admin:
            if not self.frame_form.winfo_ismapped():
                self.frame_form.pack(side=tk.LEFT, fill=tk.Y, padx=15, pady=15, before=self.frame_grid)
        else:
            self.frame_form.pack_forget()

    def actualizar_combos(self):
        cat = database.obtener_categorias()
        prov = database.obtener_proveedores()

        categorias_nombres = [c[1] for c in cat]
        with database.sqlite3.connect(database.DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT categoria FROM productos WHERE categoria IS NOT NULL AND categoria != ''")
            for row in cursor.fetchall():
                if row[0] not in categorias_nombres:
                    categorias_nombres.append(row[0])

        self.inputs["categoria"].configure(values=sorted(categorias_nombres) if categorias_nombres else ["General"])
        self.inputs["proveedor_id"].configure(values=[f"{p[0]} - {p[1]}" for p in prov] if prov else ["Sin proveedores"])

    def modal_categorias(self):
        if not self._es_admin():
            return
        win = ctk.CTkToplevel(self.app.root)
        win.title("Gestionar Categorías")
        win.geometry("420x440")
        win.configure(fg_color=("#F8FAFC", "#0F172A"))
        win.grab_set()

        ctk.CTkLabel(win, text="📂 CATEGORÍAS DE PRODUCTOS", font=("Segoe UI", 13, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(pady=(14, 8))

        frame_add = ctk.CTkFrame(win, fg_color="transparent")
        frame_add.pack(fill=tk.X, padx=18, pady=4)
        ent_nom = ctk.CTkEntry(frame_add, placeholder_text="Ej: Cervezas, Cocteles, Picadas...", height=34)
        ent_nom.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        tbl = ttk.Treeview(win, columns=("id", "nombre"), show="headings", height=11)
        tbl.heading("id", text="ID")
        tbl.heading("nombre", text="Categoría")
        tbl.column("id", width=45, anchor=tk.CENTER)
        tbl.column("nombre", width=280, anchor=tk.W)

        def recargar():
            for it in tbl.get_children():
                tbl.delete(it)
            for c in database.obtener_categorias():
                tbl.insert("", tk.END, values=(c[0], c[1]))
            self.actualizar_combos()
            if hasattr(self.app, "pos_controller") and hasattr(self.app.pos_controller, "actualizar_categorias_rapidas"):
                self.app.pos_controller.actualizar_categorias_rapidas()

        def agregar():
            nom = ent_nom.get().strip()
            if not nom:
                return
            ok, msg = database.insertar_categoria(nom)
            if ok:
                ent_nom.delete(0, tk.END)
                recargar()
            else:
                messagebox.showwarning("Atención", msg, parent=win)

        def eliminar():
            sel = tbl.selection()
            if not sel:
                return
            cid = int(tbl.item(sel[0])["values"][0])
            database.eliminar_categoria(cid)
            recargar()

        ctk.CTkButton(frame_add, text="+ Agregar", width=90, height=34, corner_radius=8, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=("Segoe UI", 10, "bold"), command=agregar).pack(side=tk.RIGHT)
        ent_nom.bind("<Return>", lambda e: agregar())

        tbl.pack(fill=tk.BOTH, expand=True, padx=18, pady=10)
        ctk.CTkButton(win, text="Eliminar Seleccionada", fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT, height=34, corner_radius=8, font=("Segoe UI", 10, "bold"), command=eliminar).pack(fill=tk.X, padx=18, pady=(0, 14))
        recargar()

    def cargar_plantilla_bar(self):
        if not self._es_admin():
            return
        if not messagebox.askyesno(
            "Plantilla Estanco / Resto-bar",
            "¿Deseas cargar las categorías y productos base de Estanco / Resto-bar (Cervezas, Aguardiente, Ron, Cocteles, Picadas y Combos)?\n\n"
            "No borra tus productos actuales; solo agrega los que no existan."
        ):
            return
        ok, msg = database.cargar_plantilla_estanco_bar()
        messagebox.showinfo("Plantilla Cargada", msg)
        self.cargar_datos(self.entry_buscar.get())
        if hasattr(self.app, "pos_controller") and hasattr(self.app.pos_controller, "actualizar_categorias_rapidas"):
            self.app.pos_controller.actualizar_categorias_rapidas()

    def importar_csv(self):
        if not self._es_admin():
            return
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo CSV de Productos",
            filetypes=[("Archivos CSV", "*.csv"), ("Todos los archivos", "*.*")]
        )
        if not ruta:
            return
        uid = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1
        ok, msg = database.importar_productos_csv(ruta, usuario_id=uid)
        if ok:
            messagebox.showinfo("Importación Exitosa", msg)
            self.cargar_datos(self.entry_buscar.get())
        else:
            messagebox.showerror("Error de Importación", msg)

    def pos_seleccionar_imagen(self):
        ruta = filedialog.askopenfilename(
            title="Seleccionar Imagen del Producto",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp *.gif")]
        )
        if ruta:
            self.app.imagen_ruta_form = ruta
            nombre_archivo = os.path.basename(ruta)
            self.lbl_img_path.configure(text=nombre_archivo, text_color=("#0F172A", "#F8FAFC"))
            self.app.actualizar_vista_previa_label(self.lbl_img_preview, ruta, (260, 72))

    def inv_on_producto_select(self, event):
        seleccion = self.tabla.selection()
        if not seleccion:
            self.lbl_inv_foto_preview.config(image="", text="Sin foto")
            self.lbl_inv_foto_preview.image = None
            return
        valores = self.tabla.item(seleccion[0])["values"]
        p_id = int(valores[0])

        with database.sqlite3.connect(database.DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT imagen_ruta FROM productos WHERE id = ?", (p_id,))
            res = cursor.fetchone()
            if res and res[0]:
                self.app.actualizar_vista_previa_label(self.lbl_inv_foto_preview, res[0], (102, 102))
            else:
                self.lbl_inv_foto_preview.config(image="", text="Sin foto")
                self.lbl_inv_foto_preview.image = None

    def inv_on_double_click(self, event):
        if not self._es_admin():
            messagebox.showinfo("Solo Lectura", "Solo el Administrador puede editar productos y costos.")
            return
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        p_id = int(self.tabla.item(seleccion[0])["values"][0])

        producto = database.obtener_producto_por_id(p_id)
        if not producto:
            messagebox.showerror("Error", "No se encontró el producto en la base de datos.")
            return

        win = ctk.CTkToplevel(self.app.root)
        win.title(f"Editar Producto: {producto[2]}")
        win.geometry("500x560")
        win.configure(fg_color=("#F8FAFC", "#0F172A"))
        win.grab_set()
        win.update_idletasks()
        win.geometry(f"+{(win.winfo_screenwidth() // 2) - 250}+{(win.winfo_screenheight() // 2) - 280}")

        frame = ctk.CTkScrollableFrame(win, fg_color="transparent")
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=16)

        ctk.CTkLabel(frame, text="✏️ Editar Producto", font=("Segoe UI", 15, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(pady=(0, 12))

        inputs = {}

        def add_entry(label_text, default_val):
            ctk.CTkLabel(frame, text=label_text, font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(5, 0))
            entry = ctk.CTkEntry(frame, font=("Segoe UI", 10), height=30, corner_radius=6)
            entry.pack(fill=tk.X, pady=(0, 5))
            entry.insert(0, str(default_val) if default_val is not None else "")
            return entry

        inputs["codigo"] = add_entry("Referencia / Código de Barras", producto[1])
        inputs["nombre"] = add_entry("Nombre del Producto *", producto[2])

        ctk.CTkLabel(frame, text="Categoría", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(5, 0))
        combo_cat = ctk.CTkComboBox(frame, values=self.inputs["categoria"].cget("values"), font=("Segoe UI", 10), height=30, corner_radius=6)
        combo_cat.pack(fill=tk.X, pady=(0, 5))
        combo_cat.set(producto[3] if producto[3] else "General")
        inputs["categoria"] = combo_cat

        ctk.CTkLabel(frame, text="Proveedor", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(5, 0))
        combo_prov = ctk.CTkComboBox(frame, values=self.inputs["proveedor_id"].cget("values"), font=("Segoe UI", 10), height=30, corner_radius=6)
        combo_prov.pack(fill=tk.X, pady=(0, 5))
        prov_val = "Seleccionar..."
        if producto[10]:
            for p_opt in combo_prov.cget("values"):
                if str(p_opt).startswith(f"{producto[10]} -"):
                    prov_val = p_opt
                    break
        combo_prov.set(prov_val)
        inputs["proveedor"] = combo_prov

        frame_precios = ctk.CTkFrame(frame, fg_color="transparent")
        frame_precios.pack(fill=tk.X, pady=5)
        f1 = ctk.CTkFrame(frame_precios, fg_color="transparent"); f1.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ctk.CTkLabel(f1, text="Costo ($)", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
        inputs["costo"] = ctk.CTkEntry(f1, font=("Segoe UI", 10), height=30, corner_radius=6)
        inputs["costo"].pack(fill=tk.X); inputs["costo"].insert(0, str(producto[4]))

        f2 = ctk.CTkFrame(frame_precios, fg_color="transparent"); f2.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        ctk.CTkLabel(f2, text="Venta ($) *", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
        inputs["venta"] = ctk.CTkEntry(f2, font=("Segoe UI", 10), height=30, corner_radius=6)
        inputs["venta"].pack(fill=tk.X); inputs["venta"].insert(0, str(producto[5]))

        frame_stock = ctk.CTkFrame(frame, fg_color="transparent")
        frame_stock.pack(fill=tk.X, pady=5)
        f3 = ctk.CTkFrame(frame_stock, fg_color="transparent"); f3.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ctk.CTkLabel(f3, text="Stock Actual", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
        inputs["stock"] = ctk.CTkEntry(f3, font=("Segoe UI", 10), height=30, corner_radius=6)
        inputs["stock"].pack(fill=tk.X); inputs["stock"].insert(0, str(producto[6]))

        f4 = ctk.CTkFrame(frame_stock, fg_color="transparent"); f4.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        ctk.CTkLabel(f4, text="Stock Mín.", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
        inputs["min_stock"] = ctk.CTkEntry(f4, font=("Segoe UI", 10), height=30, corner_radius=6)
        inputs["min_stock"].pack(fill=tk.X); inputs["min_stock"].insert(0, str(producto[7]))

        ctk.CTkLabel(frame, text="Presentación / Unidad", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(5, 0))
        combo_uni = ctk.CTkComboBox(frame, values=UNIDADES_BAR, font=("Segoe UI", 10), height=30, corner_radius=6)
        combo_uni.pack(fill=tk.X, pady=(0, 5))
        combo_uni.set(producto[9] if producto[9] else "Unidad")
        inputs["unidad"] = combo_uni

        self.ruta_img_edit = None
        def seleccionar_img_edit():
            ruta = filedialog.askopenfilename(title="Seleccionar Imagen", filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp *.gif")], parent=win)
            if ruta:
                self.ruta_img_edit = ruta
                lbl_img_status.configure(text=os.path.basename(ruta), text_color="#10B981")

        frame_img = ctk.CTkFrame(frame, fg_color="transparent")
        frame_img.pack(fill=tk.X, pady=(10, 14))
        ctk.CTkButton(frame_img, text="🖼️ Cambiar Imagen", command=seleccionar_img_edit, fg_color=("#E2E8F0", "#334155"), text_color=("#0F172A", "#F8FAFC")).pack(side=tk.LEFT)
        lbl_img_status = ctk.CTkLabel(frame_img, text="Mantener actual", font=("Segoe UI", 10), text_color="#94A3B8")
        lbl_img_status.pack(side=tk.LEFT, padx=10)

        def guardar_cambios():
            codigo = inputs["codigo"].get().strip()
            nombre = inputs["nombre"].get().strip()
            categoria = inputs["categoria"].get().strip()
            if categoria == "Seleccionar...":
                categoria = ""
            if categoria:
                database.insertar_categoria(categoria)
            proveedor_sel = inputs["proveedor"].get().strip()
            unidad = inputs["unidad"].get().strip()
            if not nombre:
                messagebox.showwarning("Error", "El nombre es obligatorio.", parent=win)
                return

            prov_id = int(proveedor_sel.split(" - ")[0]) if proveedor_sel and " - " in proveedor_sel else None
            try:
                costo = float(inputs["costo"].get() or 0)
                venta = float(inputs["venta"].get() or 0)
                stock = int(inputs["stock"].get() or 0)
                min_s = int(inputs["min_stock"].get() or 0)
            except ValueError:
                messagebox.showerror("Error", "Precios y stock deben ser numéricos.", parent=win)
                return

            imagen_destino = None
            if self.ruta_img_edit and os.path.exists(self.ruta_img_edit):
                try:
                    extension = os.path.splitext(self.ruta_img_edit)[1]
                    nombre_seguro = "".join([c for c in (codigo or nombre) if c.isalnum()])
                    imagen_destino = os.path.join(self.app.obtener_ruta_imagenes(), f"{nombre_seguro}_edit{extension}")
                    if os.path.abspath(self.ruta_img_edit) != os.path.abspath(imagen_destino):
                        shutil.copy2(self.ruta_img_edit, imagen_destino)
                except Exception:
                    pass

            uid = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1
            exito, msg = database.actualizar_producto_completo(p_id, codigo, nombre, categoria, costo, venta, stock, min_s, imagen_destino, unidad, prov_id, uid)
            if exito:
                messagebox.showinfo("Éxito", "Producto actualizado.", parent=win)
                self.cargar_datos(self.entry_buscar.get())
                win.destroy()
            else:
                messagebox.showerror("Error", msg, parent=win)

        ctk.CTkButton(frame, text="Guardar Cambios", font=("Segoe UI", 11, "bold"), fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=38, corner_radius=9, command=guardar_cambios).pack(fill=tk.X, pady=8)

    def cargar_datos(self, filtro=""):
        self.actualizar_combos()
        for item in self.tabla.get_children():
            self.tabla.delete(item)

        productos = database.obtener_productos(filtro)
        for p in productos:
            # p = (id, codigo, nombre, categoria, costo, venta, stock, min_stock, margen, unidad, es_combo)
            es_combo = p[10] if len(p) > 10 else 0
            margen_str = f"{p[8]:.1f}%" if p[8] else "0.0%"
            costo_f = f"${p[4]:,.0f}"
            venta_f = f"${p[5]:,.0f}"
            stock_mostrar = f"Combo ({database.obtener_stock_disponible_producto(p[0])})" if es_combo else p[6]
            valores = (p[0], p[1] or "---", p[2], p[3] or "", costo_f, venta_f, margen_str, stock_mostrar, p[7], p[9] or "Unidad")
            if es_combo:
                tag = "combo"
            elif p[6] <= p[7]:
                tag = "alerta"
            else:
                tag = ""
            self.tabla.insert("", tk.END, values=valores, tags=(tag,))
        self.lbl_inv_foto_preview.config(image="", text="Sin foto")
        self.lbl_inv_foto_preview.image = None

    def guardar_producto(self):
        if not self._es_admin():
            return
        codigo = self.inputs["codigo"].get().strip()
        nombre = self.inputs["nombre"].get().strip()
        categoria = self.inputs["categoria"].get().strip()
        if categoria == "Seleccionar...":
            categoria = ""
        if categoria:
            database.insertar_categoria(categoria)
        proveedor_sel = self.inputs["proveedor_id"].get().strip()
        unidad_medida = self.inputs["unidad_medida"].get().strip()

        if not codigo or not nombre:
            messagebox.showwarning("Falta información", "La Referencia y Nombre son obligatorios.")
            return

        proveedor_id = int(proveedor_sel.split(" - ")[0]) if proveedor_sel and " - " in proveedor_sel else None

        try:
            costo = float(self.inputs["costo"].get() or 0)
            venta = float(self.inputs["venta"].get() or 0)
            stock = int(self.inputs["stock"].get() or 0)
            min_stock = int(self.inputs["min_stock"].get() or 6)
        except ValueError:
            messagebox.showerror("Error", "Los precios y stock deben ser números válidos.")
            return

        imagen_destino = ""
        if self.app.imagen_ruta_form and os.path.exists(self.app.imagen_ruta_form):
            try:
                extension = os.path.splitext(self.app.imagen_ruta_form)[1]
                nombre_seguro = "".join([c for c in codigo if c.isalnum()])
                imagen_destino = os.path.join(self.app.obtener_ruta_imagenes(), f"{nombre_seguro}{extension}")
                if os.path.abspath(self.app.imagen_ruta_form) != os.path.abspath(imagen_destino):
                    shutil.copy2(self.app.imagen_ruta_form, imagen_destino)
            except Exception:
                pass

        uid = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1
        exito = database.insertar_producto(codigo, nombre, categoria, costo, venta, stock, min_stock, imagen_destino, unidad_medida, proveedor_id, uid)
        if exito:
            self.cargar_datos(self.entry_buscar.get())
            for key, entry in self.inputs.items():
                if not isinstance(entry, ctk.CTkComboBox):
                    entry.delete(0, tk.END)
                elif key == "unidad_medida":
                    entry.set("Unidad")
                else:
                    entry.set("Seleccionar...")
            self.inputs["min_stock"].insert(0, "6")
            self.app.imagen_ruta_form = ""
            self.lbl_img_path.configure(text="Sin foto", text_color="#94A3B8")
            self.lbl_img_preview.config(image="", text="Sin vista previa")
            self.lbl_img_preview.image = None
            self.inputs["codigo"].focus()
        else:
            messagebox.showerror("Error", "La Referencia ya está registrada.")

    def eliminar_producto(self):
        if not self._es_admin():
            return
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un producto a eliminar.")
            return
        p_id = int(self.tabla.item(seleccion[0])["values"][0])
        p_nombre = self.tabla.item(seleccion[0])["values"][2]
        if messagebox.askyesno("Eliminar", f"¿Estás seguro de eliminar '{p_nombre}'?"):
            exito, msg = database.eliminar_producto(p_id)
            if exito:
                self.cargar_datos(self.entry_buscar.get())
            else:
                messagebox.showerror("Error", msg)

    def registrar_merma(self):
        ok_admin, _ = self.app.solicitar_autorizacion_admin("Registrar merma o pérdida requiere autorización de Administrador.")
        if not ok_admin:
            return
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un producto para registrar merma.")
            return
        p_id = int(self.tabla.item(seleccion[0])["values"][0])
        p_nombre = self.tabla.item(seleccion[0])["values"][2]

        cant = simpledialog.askinteger("Merma", f"Cantidad a descontar de '{p_nombre}' por merma (botella rota, vencida, etc.):")
        if cant and cant > 0:
            motivo = simpledialog.askstring("Merma", "Motivo de la merma:")
            if motivo:
                uid = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1
                exito, msg = database.registrar_merma(p_id, cant, motivo, uid)
                if exito:
                    messagebox.showinfo("Éxito", msg)
                    self.cargar_datos(self.entry_buscar.get())
                else:
                    messagebox.showerror("Error", msg)

    def mostrar_kardex_seleccionado(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un producto de la tabla primero.")
            return
        valores = self.tabla.item(seleccion[0])["values"]
        KardexDialog(self.app.root, int(valores[0]), valores[2], valores[1])

    def ajustar_stock(self, cantidad):
        if not self._es_admin():
            return
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un producto de la tabla primero.")
            return
        producto_id = int(self.tabla.item(seleccion[0])["values"][0])
        uid = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1
        database.modificar_stock(producto_id, cantidad, usuario_id=uid)
        self.cargar_datos(self.entry_buscar.get())

    def modal_nuevo_combo(self):
        """Crea combos/cubetas con cantidades personalizadas por producto y cálculo de costo real."""
        if not self._es_admin():
            return
        win = ctk.CTkToplevel(self.app.root)
        win.title("Nuevo Combo / Cubeta / Promoción")
        win.geometry("560x580")
        win.configure(fg_color=("#F8FAFC", "#0F172A"))
        win.grab_set()
        win.update_idletasks()
        win.geometry(f"+{(win.winfo_screenwidth() // 2) - 280}+{max(20, (win.winfo_screenheight() // 2) - 290)}")

        ctk.CTkLabel(win, text="📦 CREAR COMBO / CUBETA / PROMOCIÓN", font=("Segoe UI", 14, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(pady=(14, 4))
        ctk.CTkLabel(
            win,
            text="Ej: 'Cubeta x6 Poker' (6 unidades) o 'Botella Aguardiente + 2 Sodas + Hielo'.\nAl venderlo se descontará automáticamente el stock exacto de cada producto.",
            font=("Segoe UI", 10), text_color=("#64748B", "#94A3B8"), justify=tk.CENTER
        ).pack(pady=(0, 10))

        frame_top = ctk.CTkFrame(win, fg_color="transparent")
        frame_top.pack(fill=tk.X, padx=22)

        ctk.CTkLabel(frame_top, text="Nombre del Combo *:", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).grid(row=0, column=0, sticky="w", pady=4)
        entry_nombre = ctk.CTkEntry(frame_top, width=280, placeholder_text="Ej: Cubeta x6 Águila Light")
        entry_nombre.grid(row=0, column=1, sticky="ew", padx=10, pady=4)

        ctk.CTkLabel(frame_top, text="Precio de Venta ($) *:", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).grid(row=1, column=0, sticky="w", pady=4)
        entry_precio = ctk.CTkEntry(frame_top, width=280, placeholder_text="Ej: 28000")
        entry_precio.grid(row=1, column=1, sticky="ew", padx=10, pady=4)

        lbl_costo_auto = ctk.CTkLabel(win, text="Costo estimado de componentes: $0  |  Utilidad: $0", font=("Segoe UI", 10, "bold"), text_color="#10B981")
        lbl_costo_auto.pack(pady=(8, 4))

        ctk.CTkLabel(win, text="Selecciona productos y su cantidad dentro del combo:", font=("Segoe UI", 11, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(anchor=tk.W, padx=22, pady=(4, 4))

        frame_prods = ctk.CTkScrollableFrame(win, height=260, fg_color=("#FFFFFF", "#1E293B"))
        frame_prods.pack(fill=tk.BOTH, expand=True, padx=22, pady=4)

        productos = database.obtener_productos("")
        controles = []  # (pid, costo, var_chk, entry_qty)

        def recalcular_costo(*_args):
            costo_sum = 0.0
            for _pid, p_costo, var_c, ent_q in controles:
                if var_c.get() == 1:
                    try:
                        q = max(1, int(ent_q.get() or 1))
                    except ValueError:
                        q = 1
                    costo_sum += p_costo * q
            try:
                p_venta = float((entry_precio.get() or "0").replace(",", ""))
            except ValueError:
                p_venta = 0.0
            util = p_venta - costo_sum
            col = "#10B981" if util >= 0 else "#EF4444"
            lbl_costo_auto.configure(text=f"Costo real componentes: ${costo_sum:,.0f}  |  Utilidad combo: ${util:,.0f}", text_color=col)

        entry_precio.bind("<KeyRelease>", recalcular_costo)

        for p in productos:
            es_combo = p[10] if len(p) > 10 else 0
            if es_combo:
                continue
            fila = ctk.CTkFrame(frame_prods, fg_color="transparent")
            fila.pack(fill=tk.X, pady=2)
            var = tk.IntVar(value=0)
            chk = ctk.CTkCheckBox(
                fila, text=f"{p[2]} (Venta: ${p[5]:,.0f} | Stock: {p[6]})",
                variable=var, font=("Segoe UI", 10), text_color=("#0F172A", "#F8FAFC"),
                command=recalcular_costo
            )
            chk.pack(side=tk.LEFT, fill=tk.X, expand=True)

            ctk.CTkLabel(fila, text="Cant:", font=("Segoe UI", 9, "bold"), text_color=("#64748B", "#94A3B8")).pack(side=tk.LEFT, padx=(4, 2))
            ent_q = ctk.CTkEntry(fila, width=48, height=26, justify="center")
            ent_q.insert(0, "1")
            ent_q.pack(side=tk.RIGHT, padx=4)
            ent_q.bind("<KeyRelease>", recalcular_costo)
            controles.append((p[0], float(p[4]), var, ent_q))

        def guardar_combo():
            nombre = entry_nombre.get().strip()
            if not nombre:
                messagebox.showerror("Error", "El nombre del combo es obligatorio.", parent=win)
                return
            try:
                precio = float(entry_precio.get().replace(",", ""))
                if precio <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Error", "Precio de venta inválido.", parent=win)
                return

            componentes = []
            for pid, _costo, var_c, ent_q in controles:
                if var_c.get() == 1:
                    try:
                        q = int(ent_q.get())
                        if q <= 0:
                            raise ValueError
                    except ValueError:
                        messagebox.showerror("Error", "Todas las cantidades de componentes deben ser enteros mayores a 0.", parent=win)
                        return
                    componentes.append({"producto_id": pid, "cantidad": q})

            if not componentes:
                messagebox.showerror("Error", "Selecciona al menos un producto para el combo.", parent=win)
                return

            ok, msg = database.crear_combo(nombre, precio, componentes)
            if ok:
                messagebox.showinfo("Combo Creado", msg, parent=win)
                self.cargar_datos(self.entry_buscar.get())
                win.destroy()
            else:
                messagebox.showerror("Error", msg, parent=win)

        ctk.CTkButton(win, text="Crear Combo", height=40, corner_radius=9, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=("Segoe UI", 11, "bold"), command=guardar_combo).pack(fill=tk.X, padx=22, pady=14)

    def imprimir_etiqueta(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un producto para generar la etiqueta.")
            return
        valores = self.tabla.item(seleccion[0])["values"]
        codigo = valores[1]
        nombre = valores[2]
        precio = valores[5]

        if not codigo or codigo == "---":
            codigo = f"PROD-{valores[0]}"
            database.modificar_codigo_producto(valores[0], codigo)
            self.cargar_datos(self.entry_buscar.get())

        import tempfile
        import webbrowser

        html_content = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Etiqueta - {nombre}</title>
    <script src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.5/dist/JsBarcode.all.min.js"></script>
    <style>
        body {{ font-family: 'Segoe UI', Arial, sans-serif; text-align: center; margin: 0; padding: 10px; background: #fff; }}
        .label-container {{ display: inline-block; border: 1px dashed #ccc; padding: 15px; border-radius: 8px; width: 50mm; height: auto; }}
        .nombre {{ font-size: 14px; font-weight: bold; margin-bottom: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }}
        .precio {{ font-size: 18px; font-weight: bold; margin-top: 5px; }}
        svg {{ max-width: 100%; height: auto; }}
        @media print {{
            body {{ padding: 0; }}
            .label-container {{ border: none; padding: 0; margin: 0; width: 100%; height: 100%; }}
            @page {{ margin: 0; size: 58mm auto; }}
        }}
    </style>
</head>
<body onload="window.print()">
    <div class="label-container">
        <div class="nombre">{nombre}</div>
        <svg id="barcode"></svg>
        <div class="precio">{precio}</div>
    </div>
    <script>
        JsBarcode("#barcode", "{codigo}", {{
            format: "CODE128",
            width: 2,
            height: 50,
            displayValue: true,
            fontSize: 14
        }});
    </script>
</body>
</html>'''

        fd, temp_path = tempfile.mkstemp(suffix=".html", text=True)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(html_content)
        webbrowser.open('file://' + os.path.abspath(temp_path))


class KardexDialog(ctk.CTkToplevel):
    def __init__(self, parent, producto_id, producto_nombre, producto_codigo):
        super().__init__(parent)
        self.producto_id = producto_id
        self.producto_nombre = producto_nombre
        self.producto_codigo = producto_codigo

        self.title(f"Kardex: {self.producto_nombre} ({self.producto_codigo})")
        self.grab_set()

        width, height = 1000, 600
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}')
        self.minsize(800, 450)

        self._configurar_estilo_kardex()
        self.crear_interfaz()
        self.cargar_datos()

    def _configurar_estilo_kardex(self):
        style = ttk.Style()
        is_dark = ctk.get_appearance_mode() == "Dark"
        if is_dark:
            bg, fg, heading_bg, heading_fg, sel_bg, sel_fg = "#1E293B", "#F1F5F9", "#0F172A", "#E2E8F0", "#475569", "#FFFFFF"
        else:
            bg, fg, heading_bg, heading_fg, sel_bg, sel_fg = "#FFFFFF", "#1E293B", "#F1F5F9", "#334155", "#E0E7FF", "#312E81"

        style.configure("Kardex.Treeview", background=bg, foreground=fg, fieldbackground=bg, font=("Segoe UI", 10), rowheight=30)
        style.configure("Kardex.Treeview.Heading", background=heading_bg, foreground=heading_fg, font=("Segoe UI", 10, "bold"))
        style.map("Kardex.Treeview", background=[('selected', sel_bg)], foreground=[('selected', sel_fg)])

    def crear_interfaz(self):
        is_dark = ctk.get_appearance_mode() == "Dark"
        frame_header = ctk.CTkFrame(self, fg_color=("#EEF2FF", "#1E293B"), corner_radius=10)
        frame_header.pack(fill=tk.X, padx=16, pady=(16, 8))

        ctk.CTkLabel(frame_header, text="📊  KARDEX DE MOVIMIENTOS", font=("Segoe UI", 18, "bold"), text_color=rc(("#1E293B", "#F8FAFC"))).pack(anchor=tk.W, padx=16, pady=(12, 2))
        ctk.CTkLabel(frame_header, text=f"Producto: {self.producto_nombre}   |   Código: {self.producto_codigo}", font=("Segoe UI", 12), text_color=rc(("#475569", "#94A3B8"))).pack(anchor=tk.W, padx=16, pady=(0, 12))

        self.frame_stats = ctk.CTkFrame(self, fg_color="transparent", height=36)
        self.frame_stats.pack(fill=tk.X, padx=16, pady=(0, 6))
        self.lbl_total_movs = ctk.CTkLabel(self.frame_stats, text="", font=("Segoe UI", 10, "bold"), text_color=rc(("#475569", "#94A3B8")))
        self.lbl_total_movs.pack(side=tk.LEFT, padx=(4, 16))
        self.lbl_entradas = ctk.CTkLabel(self.frame_stats, text="", font=("Segoe UI", 10, "bold"), text_color="#16A34A")
        self.lbl_entradas.pack(side=tk.LEFT, padx=(0, 16))
        self.lbl_salidas = ctk.CTkLabel(self.frame_stats, text="", font=("Segoe UI", 10, "bold"), text_color="#DC2626")
        self.lbl_salidas.pack(side=tk.LEFT, padx=(0, 16))

        frame_tabla = ctk.CTkFrame(self, fg_color="transparent")
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 16))

        columnas = ("fecha", "tipo", "cantidad", "stock_anterior", "stock_nuevo", "motivo", "usuario")
        self.tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings", style="Kardex.Treeview")
        headers = [
            ("Fecha / Hora", 160), ("Tipo", 90), ("Cantidad", 85),
            ("Stock Ant.", 90), ("Stock Nuevo", 95), ("Detalle / Motivo", 300), ("Usuario", 100)
        ]
        for col, (texto, ancho) in zip(columnas, headers):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, minwidth=50, anchor=tk.CENTER if col in ["tipo", "cantidad", "stock_anterior", "stock_nuevo", "usuario"] else tk.W)

        self.tabla.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)
        scrollbar = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        if is_dark:
            self.tabla.tag_configure("entrada", background="#064E3B", foreground="#6EE7B7")
            self.tabla.tag_configure("salida", background="#4C0519", foreground="#FCA5A5")
            self.tabla.tag_configure("ajuste", background="#0C4A6E", foreground="#7DD3FC")
        else:
            self.tabla.tag_configure("entrada", background="#F0FDF4", foreground="#166534")
            self.tabla.tag_configure("salida", background="#FEF2F2", foreground="#991B1B")
            self.tabla.tag_configure("ajuste", background="#EFF6FF", foreground="#1E40AF")

    def cargar_datos(self):
        for item in self.tabla.get_children():
            self.tabla.delete(item)
        movs = database.obtener_kardex_producto(self.producto_id)
        total_entradas = 0
        total_salidas = 0
        for m in movs:
            fecha, tipo, cant, stock_ant, stock_nue, motivo, usuario = m
            cant_str = f"+{cant}" if cant > 0 else f"{cant}"
            if "Ajuste" in motivo or "Migración" in motivo or "Inicial" in motivo or "Plantilla" in motivo:
                tag = "ajuste"
            elif tipo == "Entrada":
                tag = "entrada"
                total_entradas += abs(cant)
            else:
                tag = "salida"
                total_salidas += abs(cant)
            self.tabla.insert("", tk.END, values=(fecha, tipo, cant_str, stock_ant, stock_nue, motivo, usuario), tags=(tag,))

        self.lbl_total_movs.configure(text=f"Total: {len(movs)} movimientos")
        self.lbl_entradas.configure(text=f"▲ Entradas: {total_entradas} uds")
        self.lbl_salidas.configure(text=f"▼ Salidas: {total_salidas} uds")
