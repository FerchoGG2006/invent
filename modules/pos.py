"""
Módulo de Punto de Venta Rápido (POS) adaptado a Estancos y Resto-bares:
- Botonera táctil rápida por categoría (1 clic = agrega al carrito) + Vista de Lista/Tabla
- Soporte ágil para lector de código de barras (escanear + Enter)
- Envío directo del carrito a una Mesa, Barra o Domicilio
- Medios de pago Colombia (Efectivo, Nequi, Daviplata, Transferencia, Datáfono, Mixto, Fiado)
- Propina +10% rápida, Cortesía con PIN Admin y cobro con calculadora de vueltas (cobro_modal)
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import customtkinter as ctk
import database
from utils.fiscal import obtener_label_id_fiscal
from utils import theme as T
from modules.cobro_modal import mostrar_modal_cobro


class PosTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_pos
        self.categoria_activa = "⭐ Populares"
        self.modo_vista = "botonera"  # 'botonera' o 'tabla'
        self.construir_tab()

    def construir_tab(self):
        # ============================================
        # PANEL IZQUIERDO: CATÁLOGO RÁPIDO + ESCÁNER
        # ============================================
        frame_pos_left = ctk.CTkFrame(
            self.tab, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12
        )
        frame_pos_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 6), pady=10)

        frame_pos_header = ctk.CTkFrame(frame_pos_left, fg_color="transparent")
        frame_pos_header.pack(fill=tk.X, pady=(12, 6), padx=14)

        ctk.CTkLabel(frame_pos_header, text="VENTA RÁPIDA (MOSTRADOR)", font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        self.lbl_estado_nube = ctk.CTkLabel(frame_pos_header, text="Modo Local", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_MUTED)
        self.lbl_estado_nube.pack(side=tk.RIGHT, padx=(8, 0))
        self.actualizar_estado_nube()

        self.app.lbl_conexion_pos = ctk.CTkLabel(frame_pos_header, text="Red...", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_MUTED)
        self.app.lbl_conexion_pos.pack(side=tk.RIGHT, padx=8)
        self.app.verificar_conexion_async()

        # Buscador / Lector de barras + Botón alternar vista
        frame_busca_pos = ctk.CTkFrame(frame_pos_left, fg_color="transparent")
        frame_busca_pos.pack(fill=tk.X, padx=14, pady=(0, 6))

        self.entry_busca_pos = ctk.CTkEntry(
            frame_busca_pos, font=("Segoe UI", 11),
            fg_color=T.SURFACE_SUBTLE, text_color=T.TEXT_PRIMARY,
            border_color=T.BORDER_STRONG, height=34, corner_radius=8,
            placeholder_text="Escanear código de barras o buscar producto..."
        )
        self.entry_busca_pos.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self.entry_busca_pos.bind("<KeyRelease>", lambda e: self.pos_actualizar_lista_productos(self.entry_busca_pos.get()))
        self.entry_busca_pos.bind("<Return>", self.pos_on_busca_enter)

        self.btn_toggle_vista = ctk.CTkButton(
            frame_busca_pos, text="Tabla", width=82, height=34, corner_radius=8,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
            border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 10, "bold"),
            command=self.alternar_vista
        )
        self.btn_toggle_vista.pack(side=tk.RIGHT)

        # Barra de Categorías Rápidas
        self.frame_cats = ctk.CTkScrollableFrame(frame_pos_left, orientation="horizontal", height=36, fg_color="transparent")
        self.frame_cats.pack(fill=tk.X, padx=12, pady=(0, 4))

        # Contenedor principal del catálogo (cambia entre Botonera y Tabla)
        self.frame_catalogo_wrap = ctk.CTkFrame(frame_pos_left, fg_color="transparent")
        self.frame_catalogo_wrap.pack(fill=tk.BOTH, expand=True, padx=14, pady=(2, 6))

        # -- VISTA 1: BOTONERA TÁCTIL RÁPIDA (3 columnas)
        self.frame_botonera = ctk.CTkScrollableFrame(self.frame_catalogo_wrap, fg_color=T.SURFACE_SUBTLE, corner_radius=10)
        for c in range(3):
            self.frame_botonera.columnconfigure(c, weight=1)

        # -- VISTA 2: TABLA CLÁSICA CON PRECIO/NOTA/FOTO
        self.frame_vista_tabla = ctk.CTkFrame(self.frame_catalogo_wrap, fg_color="transparent")

        columnas_prod = ("id", "codigo", "nombre", "precio", "stock")
        self.tabla_pos_prod = ttk.Treeview(self.frame_vista_tabla, columns=columnas_prod, show="headings")
        headers_prod = [("ID", 38), ("Ref", 82), ("Nombre", 170), ("Precio", 80), ("Stock", 60)]
        for col, (texto, ancho) in zip(columnas_prod, headers_prod):
            self.tabla_pos_prod.heading(col, text=texto)
            self.tabla_pos_prod.column(col, width=ancho, anchor=tk.CENTER if col != "nombre" else tk.W)
        self.tabla_pos_prod.pack(fill=tk.BOTH, expand=True)
        self.tabla_pos_prod.bind("<<TreeviewSelect>>", self.pos_on_producto_select)
        self.tabla_pos_prod.bind("<Double-1>", lambda e: self.pos_agregar_al_carrito())

        frame_control_add = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        frame_control_add.pack(fill=tk.X, pady=(6, 4))

        ctk.CTkLabel(frame_control_add, text="Cant:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=0, column=0, padx=2, sticky=tk.W)
        self.entry_cant_pos = ctk.CTkEntry(frame_control_add, font=("Segoe UI", 10, "bold"), width=55, height=28, justify=tk.CENTER)
        self.entry_cant_pos.grid(row=0, column=1, padx=4, pady=2)
        self.entry_cant_pos.insert(0, "1")
        self.entry_cant_pos.bind("<Return>", self.pos_on_cant_enter)

        ctk.CTkLabel(frame_control_add, text="Precio ($):", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=0, column=2, padx=2, sticky=tk.W)
        self.entry_precio_pos = ctk.CTkEntry(frame_control_add, font=("Segoe UI", 10, "bold"), width=88, height=28, justify=tk.CENTER)
        self.entry_precio_pos.grid(row=0, column=3, padx=4, pady=2)
        self.entry_precio_pos.bind("<Return>", self.pos_on_precio_enter)

        ctk.CTkLabel(frame_control_add, text="Nota:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=1, column=0, padx=2, sticky=tk.W)
        self.entry_nota_pos = ctk.CTkEntry(frame_control_add, font=("Segoe UI", 10), height=28, placeholder_text="Ej: bien fría, sin hielo...")
        self.entry_nota_pos.grid(row=1, column=1, columnspan=3, sticky=tk.EW, padx=4, pady=2)
        self.entry_nota_pos.bind("<Return>", self.pos_on_precio_enter)

        ctk.CTkButton(
            frame_control_add, text="+ Agregar", font=("Segoe UI", 10, "bold"),
            fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, height=32, corner_radius=8,
            command=self.pos_agregar_al_carrito
        ).grid(row=0, column=4, rowspan=2, padx=8, sticky=tk.NS)

        frame_pos_preview = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        frame_pos_preview.pack(fill=tk.X, pady=(4, 4))
        frame_pos_img_container = ctk.CTkFrame(frame_pos_preview, fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, border_width=1, width=180, height=90, corner_radius=6)
        frame_pos_img_container.pack(side=tk.LEFT)
        frame_pos_img_container.pack_propagate(False)
        self.lbl_pos_foto_preview = tk.Label(frame_pos_img_container, text="Sin foto", font=("Segoe UI", 9, "italic"), bg="#F8FAFC", fg="#94A3B8", compound="center")
        self.lbl_pos_foto_preview.pack(expand=True, fill=tk.BOTH)

        # Barra inferior de nota rápida para modo botonera
        frame_nota_rapida = ctk.CTkFrame(frame_pos_left, fg_color="transparent")
        frame_nota_rapida.pack(fill=tk.X, padx=14, pady=(0, 10))
        ctk.CTkLabel(frame_nota_rapida, text="Nota rápida:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_MUTED).pack(side=tk.LEFT, padx=(0, 6))
        self.entry_nota_rapida = ctk.CTkEntry(
            frame_nota_rapida, height=30, corner_radius=8,
            fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            placeholder_text="Opcional (ej: michelada con mango, hielo aparte)"
        )
        self.entry_nota_rapida.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Mostrar botonera por defecto
        self.frame_botonera.pack(fill=tk.BOTH, expand=True)

        # ============================================
        # PANEL DERECHO: CARRITO Y COBRO RÁPIDO
        # ============================================
        frame_pos_right = ctk.CTkFrame(
            self.tab, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12
        )
        frame_pos_right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 10), pady=10)

        hdr_carro = ctk.CTkFrame(frame_pos_right, fg_color="transparent")
        hdr_carro.pack(fill=tk.X, padx=14, pady=(12, 4))
        ctk.CTkLabel(hdr_carro, text="CARRITO DE VENTA", font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        ctk.CTkButton(
            hdr_carro, text="Enviar a Mesa", width=116, height=30, corner_radius=8,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
            border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 10, "bold"),
            command=self.enviar_carrito_a_mesa
        ).pack(side=tk.RIGHT)

        # Tabla Carrito
        frame_tabla_carro = ctk.CTkFrame(frame_pos_right, fg_color="transparent")
        frame_tabla_carro.pack(fill=tk.BOTH, expand=True, padx=14, pady=6)

        columnas_carro = ("id", "codigo", "nombre", "precio", "cantidad", "total", "nota")
        self.tabla_carro = ttk.Treeview(frame_tabla_carro, columns=columnas_carro, show="headings")
        headers_carro = [("ID", 35), ("Ref", 68), ("Nombre", 140), ("Precio", 68), ("Cant.", 46), ("Total", 76), ("Nota", 75)]
        for col, (texto, ancho) in zip(columnas_carro, headers_carro):
            self.tabla_carro.heading(col, text=texto)
            self.tabla_carro.column(col, width=ancho, anchor=tk.CENTER if col not in ["nombre", "nota"] else tk.W)

        scroll_c = ttk.Scrollbar(frame_tabla_carro, orient=tk.VERTICAL, command=self.tabla_carro.yview)
        self.tabla_carro.configure(yscrollcommand=scroll_c.set)
        self.tabla_carro.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_c.pack(side=tk.RIGHT, fill=tk.Y)

        # Controles de línea del carrito (neutros limpios + Quitar en rojo suave)
        fila_carro_ctrl = ctk.CTkFrame(frame_pos_right, fg_color="transparent")
        fila_carro_ctrl.pack(fill=tk.X, padx=14, pady=(0, 8))
        ctk.CTkButton(
            fila_carro_ctrl, text="+1", width=40, height=28, corner_radius=7,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 10, "bold"),
            command=lambda: self.pos_ajustar_cantidad_carrito(1)
        ).pack(side=tk.LEFT, padx=(0, 4))
        ctk.CTkButton(
            fila_carro_ctrl, text="-1", width=40, height=28, corner_radius=7,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 10, "bold"),
            command=lambda: self.pos_ajustar_cantidad_carrito(-1)
        ).pack(side=tk.LEFT, padx=3)
        ctk.CTkButton(
            fila_carro_ctrl, text="Quitar", width=64, height=28, corner_radius=7,
            fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1,
            text_color=T.DANGER_TEXT, font=("Segoe UI", 10, "bold"),
            command=self.pos_quitar_del_carrito
        ).pack(side=tk.LEFT, padx=3)
        ctk.CTkButton(
            fila_carro_ctrl, text="Vaciar", width=60, height=28, corner_radius=7,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.TEXT_MUTED, font=("Segoe UI", 10, "bold"),
            command=self.pos_vaciar_carrito
        ).pack(side=tk.LEFT, padx=3)

        ctk.CTkButton(
            fila_carro_ctrl, text="Dividir", width=68, height=28, corner_radius=7,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 10, "bold"),
            command=self.pos_dividir_cuenta
        ).pack(side=tk.RIGHT, padx=(4, 0))
        ctk.CTkButton(
            fila_carro_ctrl, text="Cortesía", width=76, height=28, corner_radius=7,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 10, "bold"),
            command=self.pos_registrar_cortesia
        ).pack(side=tk.RIGHT, padx=3)

        # Panel Cliente (compacto)
        frame_cliente = ctk.CTkFrame(frame_pos_right, fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=8)
        frame_cliente.pack(fill=tk.X, padx=14, pady=4)

        frame_cliente_grid = ctk.CTkFrame(frame_cliente, fg_color="transparent")
        frame_cliente_grid.pack(fill=tk.X, pady=6, padx=8)
        frame_cliente_grid.columnconfigure(0, weight=1)
        frame_cliente_grid.columnconfigure(1, weight=1)

        cell_name = ctk.CTkFrame(frame_cliente_grid, fg_color="transparent")
        cell_name.grid(row=0, column=0, padx=4, sticky="ew")
        ctk.CTkLabel(cell_name, text="Cliente (Opcional)", font=("Segoe UI", 9, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W)
        self.app.entry_cliente_nombre = ctk.CTkEntry(cell_name, font=("Segoe UI", 10), height=28, corner_radius=6, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        self.app.entry_cliente_nombre.pack(fill=tk.X)

        cell_id = ctk.CTkFrame(frame_cliente_grid, fg_color="transparent")
        cell_id.grid(row=0, column=1, padx=4, sticky="ew")
        pais = self.app.config.get("pais_operacion", "Colombia") if self.app.config else "Colombia"
        self.app.lbl_cliente_identificacion = ctk.CTkLabel(cell_id, text=obtener_label_id_fiscal(pais), font=("Segoe UI", 9, "bold"), text_color=T.TEXT_MUTED)
        self.app.lbl_cliente_identificacion.pack(anchor=tk.W)
        self.app.entry_cliente_identificacion = ctk.CTkEntry(cell_id, font=("Segoe UI", 10), height=28, corner_radius=6, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        self.app.entry_cliente_identificacion.pack(fill=tk.X)
        self.app.entry_cliente_identificacion.bind("<Return>", self.pos_buscar_cliente_por_id)
        self.app.entry_cliente_identificacion.bind("<FocusOut>", self.pos_buscar_cliente_por_id)

        # Panel de Descuento, Propina (+10%), Total y Cobro
        frame_total = ctk.CTkFrame(frame_pos_right, fg_color="transparent")
        frame_total.pack(fill=tk.X, padx=14, pady=(6, 12))

        frame_extras = ctk.CTkFrame(frame_total, fg_color="transparent")
        frame_extras.pack(fill=tk.X, pady=(0, 8))

        ctk.CTkLabel(frame_extras, text="Desc ($):", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
        self.entry_descuento = ctk.CTkEntry(frame_extras, width=72, font=("Segoe UI", 10), height=28, corner_radius=6, fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        self.entry_descuento.pack(side=tk.LEFT, padx=(4, 10))
        self.entry_descuento.insert(0, "0")
        self.entry_descuento.bind("<KeyRelease>", lambda e: self.pos_actualizar_tabla_carrito())

        ctk.CTkLabel(frame_extras, text="Propina ($):", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
        self.entry_propina = ctk.CTkEntry(frame_extras, width=72, font=("Segoe UI", 10), height=28, corner_radius=6, fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        self.entry_propina.pack(side=tk.LEFT, padx=(4, 4))
        self.entry_propina.insert(0, "0")
        self.entry_propina.bind("<KeyRelease>", lambda e: self.pos_actualizar_tabla_carrito())

        ctk.CTkButton(
            frame_extras, text="+10%", width=46, height=28, corner_radius=7,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 9, "bold"), command=self.aplicar_propina_10
        ).pack(side=tk.LEFT, padx=3)

        # Selector de Medio de Pago rápido
        self.combo_pago = ctk.CTkComboBox(frame_extras, values=database.METODOS_PAGO, font=("Segoe UI", 10, "bold"), height=28, width=120, corner_radius=7)
        self.combo_pago.pack(side=tk.RIGHT)
        self.combo_pago.set("Efectivo")
        ctk.CTkLabel(frame_extras, text="Pago:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.RIGHT, padx=(6, 4))

        # Fila del Total Sobrio + Único Botón Principal Dorado COBRAR
        frame_cobrar = ctk.CTkFrame(frame_total, fg_color="transparent")
        frame_cobrar.pack(fill=tk.X)

        self.lbl_total_pos = ctk.CTkLabel(frame_cobrar, text="TOTAL: $0", font=("Segoe UI", 22, "bold"), text_color=T.TEXT_PRIMARY)
        self.lbl_total_pos.pack(side=tk.LEFT)

        ctk.CTkButton(
            frame_cobrar, text="COBRAR (F12)", font=("Segoe UI", 13, "bold"),
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT,
            height=42, width=175, corner_radius=9, command=self.pos_procesar_venta
        ).pack(side=tk.RIGHT)

        self.actualizar_categorias_rapidas()

    def alternar_vista(self):
        if self.modo_vista == "botonera":
            self.modo_vista = "tabla"
            self.frame_botonera.pack_forget()
            self.frame_vista_tabla.pack(fill=tk.BOTH, expand=True)
            self.btn_toggle_vista.configure(text="Botonera")
        else:
            self.modo_vista = "botonera"
            self.frame_vista_tabla.pack_forget()
            self.frame_botonera.pack(fill=tk.BOTH, expand=True)
            self.btn_toggle_vista.configure(text="Tabla")
        self.pos_actualizar_lista_productos(self.entry_busca_pos.get())

    def actualizar_categorias_rapidas(self):
        for w in self.frame_cats.winfo_children():
            w.destroy()

        cats = ["⭐ Populares", "Todas"] + [c[1] for c in database.obtener_categorias()]
        for cat_nom in cats:
            activa = (cat_nom == self.categoria_activa)
            ctk.CTkButton(
                self.frame_cats, text=cat_nom, height=28, width=85, corner_radius=14,
                font=("Segoe UI", 10, "bold"),
                fg_color=T.ACTIVE_BG if activa else T.NEUTRAL_BG,
                hover_color=T.ACTIVE_HOVER if activa else T.NEUTRAL_HOVER,
                text_color=T.ACTIVE_TEXT if activa else T.TEXT_SECONDARY,
                border_width=0 if activa else 1,
                border_color=T.BORDER_SUBTLE,
                command=lambda cn=cat_nom: self._seleccionar_categoria(cn)
            ).pack(side=tk.LEFT, padx=3)

    def _seleccionar_categoria(self, cat_nom):
        self.categoria_activa = cat_nom
        self.actualizar_categorias_rapidas()
        self.pos_actualizar_lista_productos(self.entry_busca_pos.get())

    def _cargar_botonera(self, filtro=""):
        for w in self.frame_botonera.winfo_children():
            w.destroy()

        if filtro.strip():
            prods = database.obtener_productos(filtro.strip())[:30]
            lista = [(p[0], p[1] or "", p[2], p[5], p[6], p[10] if len(p) > 10 else 0) for p in prods]
        elif self.categoria_activa == "⭐ Populares":
            prods = database.obtener_productos_rapidos(limite=24)
            lista = [(p[0], p[1] or "", p[2], p[4], p[5], p[6]) for p in prods]
        else:
            prods = database.obtener_productos("", categoria=self.categoria_activa)[:36]
            lista = [(p[0], p[1] or "", p[2], p[5], p[6], p[10] if len(p) > 10 else 0) for p in prods]

        if not lista:
            ctk.CTkLabel(
                self.frame_botonera,
                text="No hay productos aquí.\nVe a Inventario y carga la plantilla o crea tus productos.",
                font=("Segoe UI", 11, "italic"), text_color=T.TEXT_MUTED, justify=tk.CENTER
            ).grid(row=0, column=0, columnspan=3, pady=40)
            return

        for idx, (pid, cod, nom, precio, stock, es_combo) in enumerate(lista):
            r = idx // 3
            c = idx % 3
            stock_real = database.obtener_stock_disponible_producto(pid) if es_combo else stock
            sin_stock = stock_real <= 0
            nom_corto = (nom[:18] + "..") if len(nom) > 20 else nom
            etiqueta_stock = "AGOTADO" if sin_stock else (f"Combo · {stock_real}" if es_combo else f"Stock: {stock_real}")

            bg_btn = T.DANGER_SOFT_BG if sin_stock else T.SURFACE_BG
            bd_btn = T.DANGER_SOFT_BORDER if sin_stock else (T.ACCENT_SOFT_BORDER if es_combo else T.BORDER_SUBTLE)
            fg_txt = T.DANGER_TEXT if sin_stock else T.TEXT_PRIMARY

            btn = ctk.CTkButton(
                self.frame_botonera,
                text=f"{nom_corto}\n${precio:,.0f}\n{etiqueta_stock}",
                height=68, corner_radius=9,
                font=("Segoe UI", 10, "bold"),
                fg_color=bg_btn,
                hover_color=T.NEUTRAL_BG if not sin_stock else T.DANGER_SOFT_BG,
                text_color=fg_txt,
                border_color=bd_btn, border_width=1,
                command=lambda p=(pid, cod, nom, precio): self._agregar_rapido_click(*p)
            )
            btn.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")

    def _agregar_rapido_click(self, pid, codigo, nombre, precio):
        nota = self.entry_nota_rapida.get().strip() if hasattr(self, "entry_nota_rapida") else ""
        self._agregar_item_directo(pid, codigo, nombre, float(precio), 1, nota)
        if hasattr(self, "entry_nota_rapida"):
            self.entry_nota_rapida.delete(0, tk.END)

    def _agregar_item_directo(self, p_id, p_codigo, p_nombre, precio_venta, cantidad=1, nota=""):
        stock_disp = database.obtener_stock_disponible_producto(p_id)
        stock_en_carrito = sum(item["cantidad"] for item in self.app.carrito if item["id"] == p_id)
        if stock_en_carrito + cantidad > stock_disp:
            messagebox.showwarning("Sin stock suficiente", f"No puedes agregar esa cantidad de '{p_nombre}'. Stock disponible: {stock_disp}")
            return False

        carrito_item = next((item for item in self.app.carrito if item["id"] == p_id and item.get("nota", "") == nota and item["precio"] == precio_venta), None)
        if carrito_item:
            carrito_item["cantidad"] += cantidad
        else:
            self.app.carrito.append({
                "id": p_id,
                "codigo": p_codigo,
                "nombre": p_nombre,
                "precio": precio_venta,
                "cantidad": cantidad,
                "nota": nota,
            })
        self.pos_actualizar_tabla_carrito()
        return True

    def pos_buscar_cliente_por_id(self, event=None):
        identificacion = self.app.entry_cliente_identificacion.get().strip()
        if not identificacion:
            return
        cliente = database.buscar_cliente_por_identificacion(identificacion)
        if cliente:
            self.app.entry_cliente_nombre.delete(0, tk.END)
            self.app.entry_cliente_nombre.insert(0, cliente[1])

    def actualizar_estado_nube(self):
        from utils import sync
        estado = sync.estado_sincronizacion
        if estado == "Sincronizado":
            self.lbl_estado_nube.configure(text=f"☁️ Nube OK ({sync.ultimo_intento})", text_color="#10B981")
        elif estado == "Sincronizando...":
            self.lbl_estado_nube.configure(text="☁️ Sincronizando...", text_color="#F59E0B")
        elif estado == "Error de conexión":
            self.lbl_estado_nube.configure(text="🔴 Error Nube", text_color="#EF4444")
        else:
            self.lbl_estado_nube.configure(text="💾 Modo Local", text_color="#94A3B8")
        self.app.root.after(5000, self.actualizar_estado_nube)

    def pos_actualizar_lista_productos(self, filtro=""):
        if self.modo_vista == "botonera":
            self._cargar_botonera(filtro)
        for item in self.tabla_pos_prod.get_children():
            self.tabla_pos_prod.delete(item)
        cat = None if (filtro.strip() or self.categoria_activa in ("⭐ Populares", "Todas")) else self.categoria_activa
        productos = database.obtener_productos(filtro, categoria=cat)
        for p in productos:
            es_combo = p[10] if len(p) > 10 else 0
            stock_disp = database.obtener_stock_disponible_producto(p[0]) if es_combo else p[6]
            self.tabla_pos_prod.insert("", tk.END, values=(p[0], p[1] or "---", p[2], f"${p[5]:,.0f}", stock_disp))

    def pos_on_producto_select(self, event):
        seleccion = self.tabla_pos_prod.selection()
        if not seleccion:
            self.lbl_pos_foto_preview.config(image="", text="Sin foto")
            self.lbl_pos_foto_preview.image = None
            return
        item = self.tabla_pos_prod.item(seleccion[0])["values"]
        p_id = int(item[0])

        with database.sqlite3.connect(database.DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT precio_costo, precio_venta, imagen_ruta FROM productos WHERE id = ?", (p_id,))
            res = cursor.fetchone()
            if res:
                self.app.selected_cost_price = res[0]
                self.app.selected_sell_price = res[1]
                self.entry_precio_pos.delete(0, tk.END)
                self.entry_precio_pos.insert(0, f"{res[1]:.0f}")
                self.entry_nota_pos.delete(0, tk.END)
                if res[2]:
                    self.app.actualizar_vista_previa_label(self.lbl_pos_foto_preview, res[2], (170, 82))
                else:
                    self.lbl_pos_foto_preview.config(image="", text="Sin foto")
                    self.lbl_pos_foto_preview.image = None

    def pos_agregar_al_carrito(self):
        seleccion = self.tabla_pos_prod.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un producto de la lista primero.")
            return
        try:
            cantidad = int(self.entry_cant_pos.get())
            if cantidad <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "La cantidad debe ser un entero mayor a 0.")
            return
        try:
            precio_venta = float(self.entry_precio_pos.get().replace(",", ""))
            if precio_venta <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Precio de venta inválido.")
            return

        # Control antifraude: si el cajero baja el precio de lista, pedir PIN Admin
        if precio_venta < self.app.selected_sell_price and hasattr(self.app, "es_admin") and not self.app.es_admin():
            ok_adm, _ = self.app.solicitar_autorizacion_admin(
                f"Rebajar precio de ${self.app.selected_sell_price:,.0f} a ${precio_venta:,.0f} requiere autorización de Administrador."
            )
            if not ok_adm:
                return

        if precio_venta < self.app.selected_cost_price:
            if not messagebox.askyesno(
                "⚠️ Advertencia de Pérdidas",
                f"El precio (${precio_venta:,.0f}) es menor al costo (${self.app.selected_cost_price:,.0f}).\n¿Continuar de todas formas?"
            ):
                return

        item_sel = self.tabla_pos_prod.item(seleccion[0])["values"]
        nota = self.entry_nota_pos.get().strip()
        if self._agregar_item_directo(int(item_sel[0]), item_sel[1], item_sel[2], precio_venta, cantidad, nota):
            self.entry_cant_pos.delete(0, tk.END)
            self.entry_cant_pos.insert(0, "1")
            self.entry_nota_pos.delete(0, tk.END)

    def pos_actualizar_tabla_carrito(self):
        for item in self.tabla_carro.get_children():
            self.tabla_carro.delete(item)

        total_acumulado = 0.0
        for item in self.app.carrito:
            total_item = item["precio"] * item["cantidad"]
            total_acumulado += total_item
            self.tabla_carro.insert("", tk.END, values=(
                item["id"], item["codigo"], item["nombre"],
                f"${item['precio']:,.0f}", item["cantidad"], f"${total_item:,.0f}", item.get("nota", "")
            ))

        try:
            desc = float((self.entry_descuento.get() or "0").replace(",", ""))
            prop = float((self.entry_propina.get() or "0").replace(",", ""))
        except ValueError:
            desc, prop = 0.0, 0.0

        total_final = max(0.0, total_acumulado - desc) + prop
        self.lbl_total_pos.configure(text=f"TOTAL: ${total_final:,.0f}")
        return total_final

    def aplicar_propina_10(self):
        sub = sum(item["precio"] * item["cantidad"] for item in self.app.carrito)
        pct = float((self.app.config or {}).get("propina_porcentaje", 10.0))
        prop = round(sub * (pct / 100.0))
        self.entry_propina.delete(0, tk.END)
        self.entry_propina.insert(0, f"{prop:.0f}")
        self.pos_actualizar_tabla_carrito()

    def pos_ajustar_cantidad_carrito(self, delta):
        sel = self.tabla_carro.selection()
        if not sel:
            return
        vals = self.tabla_carro.item(sel[0])["values"]
        item_id, item_nota = int(vals[0]), str(vals[6])
        for idx, item in enumerate(self.app.carrito):
            if item["id"] == item_id and item.get("nota", "") == item_nota:
                nueva = item["cantidad"] + delta
                if nueva <= 0:
                    self.app.carrito.pop(idx)
                else:
                    disp = database.obtener_stock_disponible_producto(item_id)
                    en_carro_otros = sum(x["cantidad"] for j, x in enumerate(self.app.carrito) if x["id"] == item_id and j != idx)
                    if en_carro_otros + nueva > disp:
                        messagebox.showwarning("Sin stock", f"Stock máximo disponible: {disp}")
                        return
                    item["cantidad"] = nueva
                break
        self.pos_actualizar_tabla_carrito()

    def pos_quitar_del_carrito(self):
        seleccion = self.tabla_carro.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un artículo del carrito para quitarlo.")
            return
        vals = self.tabla_carro.item(seleccion[0])["values"]
        item_id, item_nota = int(vals[0]), str(vals[6])
        for idx, item in enumerate(self.app.carrito):
            if item["id"] == item_id and item.get("nota", "") == item_nota:
                self.app.carrito.pop(idx)
                break
        self.pos_actualizar_tabla_carrito()

    def pos_vaciar_carrito(self):
        if self.app.carrito and messagebox.askyesno("Vaciar Carrito", "¿Limpiar todos los productos del carrito?"):
            self.app.carrito = []
            self.pos_actualizar_tabla_carrito()

    def enviar_carrito_a_mesa(self):
        """Transfiere los productos del carrito de mostrador a una Mesa o Barra abierta."""
        if not self.app.carrito:
            messagebox.showwarning("Carrito vacío", "Agrega productos primero para enviarlos a una mesa.")
            return

        mesas = database.obtener_mesas()
        if not mesas:
            messagebox.showinfo("Mesas", "No hay mesas configuradas.")
            return

        win = ctk.CTkToplevel(self.app.root)
        win.title("Enviar Carrito a Mesa / Cuenta")
        win.geometry("360x220")
        win.configure(fg_color=T.CANVAS_BG)
        win.grab_set()

        ctk.CTkLabel(win, text="Selecciona Mesa / Barra / Domicilio:", font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=14)
        opciones = [f"{m['id']} - {m['nombre']} ({m['estado']})" for m in mesas]
        combo = ctk.CTkComboBox(win, values=opciones, width=280, height=34)
        combo.pack(pady=8)
        combo.set(opciones[0])

        def confirmar():
            mesa_id = int(combo.get().split(" - ")[0])
            mesero = (self.app.current_user.get("nombre") or self.app.current_user.get("usuario")) if getattr(self.app, "current_user", None) else ""
            mesa = database.obtener_mesa_por_id(mesa_id)
            if mesa and mesa["estado"] == "Libre":
                database.abrir_mesa(mesa_id, cliente_nombre=self.app.entry_cliente_nombre.get().strip(), mesero=mesero)
            for item in self.app.carrito:
                ok, msg = database.agregar_item_mesa(mesa_id, item["id"], item["codigo"], item["nombre"], item["precio"], item["cantidad"], item.get("nota", ""))
                if not ok:
                    messagebox.showwarning("Atención", msg, parent=win)
                    return
            self.app.carrito = []
            self.pos_actualizar_tabla_carrito()
            win.destroy()
            messagebox.showinfo("Enviado", f"Productos cargados a {combo.get().split(' - ')[1]}.")
            if hasattr(self.app, "mesas_controller"):
                self.app.mesas_controller.seleccionar_mesa(mesa_id)
                self.app.notebook.set(" 🍻 Mesas y Barra ")
                self.app.on_tab_changed()

        ctk.CTkButton(win, text="Cargar a Cuenta", fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=36, corner_radius=8, font=("Segoe UI", 11, "bold"), command=confirmar).pack(pady=16)

    def pos_dividir_cuenta(self):
        total = self.pos_actualizar_tabla_carrito()
        if total <= 0:
            return
        personas = simpledialog.askinteger("Dividir Cuenta", "¿Entre cuántas personas se dividirá la cuenta?", minvalue=2, maxvalue=50, parent=self.tab)
        if personas:
            por_persona = total / personas
            messagebox.showinfo("División de Cuenta", f"Total: ${total:,.0f}\nDividido entre {personas} personas:\n\nCada uno paga: ${por_persona:,.0f}")

    def pos_registrar_cortesia(self):
        if not self.app.carrito:
            messagebox.showwarning("Carrito vacío", "No hay productos para registrar cortesía.")
            return
        ok_adm, admin_user = self.app.solicitar_autorizacion_admin("Registrar una cortesía ($0) requiere autorización de Administrador.")
        if not ok_adm:
            return

        carrito_cortesia = [dict(it, precio=0.0) for it in self.app.carrito]
        exito, _res = mostrar_modal_cobro(
            self.app,
            items=carrito_cortesia,
            cliente_nombre=self.app.entry_cliente_nombre.get().strip(),
            cliente_identificacion=self.app.entry_cliente_identificacion.get().strip(),
            es_cortesia=1,
            autorizado_por=admin_user,
        )
        if exito:
            self._limpiar_post_venta()

    def pos_procesar_venta(self, event=None):
        if not self.app.carrito:
            messagebox.showwarning("Carrito vacío", "No hay productos en el carrito para cobrar.")
            return

        try:
            descuento = float((self.entry_descuento.get() or "0").replace(",", ""))
            propina = float((self.entry_propina.get() or "0").replace(",", ""))
        except ValueError:
            descuento, propina = 0.0, 0.0

        cli_nom = self.app.entry_cliente_nombre.get().strip()
        cli_id = self.app.entry_cliente_identificacion.get().strip()

        exito, _res = mostrar_modal_cobro(
            self.app,
            items=list(self.app.carrito),
            metodo_inicial=self.combo_pago.get(),
            descuento_inicial=descuento,
            propina_inicial=propina,
            cliente_nombre=cli_nom,
            cliente_identificacion=cli_id,
            tipo_servicio="Mostrador",
        )
        if exito:
            if cli_id and cli_nom and not database.buscar_cliente_por_identificacion(cli_id):
                if messagebox.askyesno("Nuevo Cliente", f"¿Guardar a '{cli_nom}' como cliente recurrente?"):
                    database.guardar_cliente(cli_nom, cli_id, "", "", "")
            self._limpiar_post_venta()

    def _limpiar_post_venta(self):
        self.app.carrito = []
        self.entry_descuento.delete(0, tk.END)
        self.entry_descuento.insert(0, "0")
        self.entry_propina.delete(0, tk.END)
        self.entry_propina.insert(0, "0")
        self.combo_pago.set("Efectivo")
        self.app.entry_cliente_nombre.delete(0, tk.END)
        self.app.entry_cliente_identificacion.delete(0, tk.END)
        self.pos_actualizar_tabla_carrito()
        self.entry_busca_pos.delete(0, tk.END)
        self.pos_actualizar_lista_productos("")
        self.entry_busca_pos.focus_set()

    def pos_on_busca_enter(self, event):
        busqueda = self.entry_busca_pos.get().strip()
        if not busqueda:
            return
        prods = database.obtener_productos(busqueda)
        if not prods:
            return
        # Si coincide exactamente el código de barras o hay un único resultado, agregar directo
        exacto = next((p for p in prods if str(p[1] or "").strip().lower() == busqueda.lower()), None)
        elegido = exacto or (prods[0] if len(prods) == 1 else None)
        if elegido:
            nota = self.entry_nota_rapida.get().strip() if hasattr(self, "entry_nota_rapida") else ""
            self._agregar_item_directo(elegido[0], elegido[1] or "", elegido[2], float(elegido[5]), 1, nota)
            self.entry_busca_pos.delete(0, tk.END)
            self.pos_actualizar_lista_productos("")
            self.entry_busca_pos.focus_set()
        elif self.modo_vista == "tabla":
            children = self.tabla_pos_prod.get_children()
            if children:
                self.tabla_pos_prod.selection_set(children[0])
                self.pos_on_producto_select(None)
                self.entry_cant_pos.focus_set()

    def pos_on_cant_enter(self, event):
        self.entry_precio_pos.focus_set()
        self.entry_precio_pos.select_range(0, tk.END)

    def pos_on_precio_enter(self, event):
        self.pos_agregar_al_carrito()
