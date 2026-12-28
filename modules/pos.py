"""
Módulo de Venta Rápida (Mostrador) adaptado a Estancos y Resto-bares:
- Catálogo visual en tarjetas de 3 columnas con ilustración/foto, presentación, stock y botón +
- Buscador unificado con lector de código de barras (Enter) y atajo F2 + vista Tabla opcional
- Toast flotante de confirmación ("Producto agregado") y resaltado dorado del último ítem
- Panel derecho "Pedido actual" con filas visuales, steppers (- qty +), notas, dividir cuenta,
  cliente desplegable, descuento, propina +10%, métodos de pago seleccionables y CTA Cobrar (F12)
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import customtkinter as ctk
import database
from utils.fiscal import obtener_label_id_fiscal
from utils.branding import (
    cargar_icono_ctk,
    cargar_imagen_producto_ctk,
    separar_nombre_presentacion,
)
from utils import theme as T
from modules.cobro_modal import mostrar_modal_cobro


def _fmt_cop(valor):
    """Formatea pesos colombianos con separador de miles por punto (ej. $6.500)."""
    try:
        return f"${float(valor):,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return "$0"


class _PagoProxy:
    """Adaptador compatible con combo_pago.get()/set() respaldado por las tarjetas de pago."""

    def __init__(self, pos_tab):
        self._pos = pos_tab

    def get(self):
        return self._pos.metodo_pago_actual

    def set(self, valor):
        self._pos._seleccionar_metodo_pago(valor)


class PosTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_pos
        self.categoria_activa = "Populares"
        self.modo_vista = "botonera"  # 'botonera' o 'tabla'
        self.metodo_pago_actual = "Efectivo"
        self.combo_pago = _PagoProxy(self)

        self._ultimo_producto_id = None
        self._ultimo_carro_clave = None
        self._toast_after_id = None
        self._cliente_expandido = False
        self._panel_ajuste_activo = None  # None | 'descuento' | 'propina'
        self._nota_proxima = ""
        self._pay_buttons = {}
        self._pay_labels_map = {
            "Efectivo": "Efectivo",
            "Datáfono": "Tarjeta",
            "Transferencia": "Transferencia",
            "Nequi": "Nequi",
            "Daviplata": "Daviplata",
            "Mixto": "Mixto",
            "Fiado": "Fiado",
        }

        self.construir_tab()

    # ==========================================================
    # CONSTRUCCIÓN DE LA INTERFAZ (DISEÑO RONDA v1.4)
    # ==========================================================
    def construir_tab(self):
        self.tab.configure(fg_color=T.CANVAS_BG)

        # ============================================
        # PANEL DERECHO: PEDIDO ACTUAL (TARJETA FIJA 390px)
        # ============================================
        self.frame_pos_right = ctk.CTkFrame(
            self.tab, width=390, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=18
        )
        self.frame_pos_right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 14), pady=14)
        self.frame_pos_right.pack_propagate(False)

        self._construir_panel_pedido()

        # ============================================
        # PANEL CENTRAL: VENTA RÁPIDA (CATÁLOGO VISUAL)
        # ============================================
        self.frame_pos_left = ctk.CTkFrame(self.tab, fg_color="transparent", corner_radius=0)
        self.frame_pos_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(18, 14), pady=14)

        self._construir_panel_catalogo()
        self.actualizar_categorias_rapidas()

    def _construir_panel_catalogo(self):
        # 1. Encabezado: "Venta rápida" + indicador "● En línea"
        hdr = ctk.CTkFrame(self.frame_pos_left, fg_color="transparent")
        hdr.pack(fill=tk.X, pady=(0, 12))

        ctk.CTkLabel(
            hdr, text="Venta rápida", font=("Segoe UI", 24, "bold"),
            text_color=T.TEXT_PRIMARY, anchor="w"
        ).pack(side=tk.LEFT)

        self.app.lbl_conexion_pos = ctk.CTkLabel(
            hdr, text="● En línea", font=("Segoe UI", 12, "bold"),
            text_color=T.SUCCESS_TEXT
        )
        self.app.lbl_conexion_pos.pack(side=tk.RIGHT, pady=(6, 0))
        self.app.verificar_conexion_async()

        self.lbl_estado_nube = ctk.CTkLabel(hdr, text="", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_MUTED)
        self.lbl_estado_nube.pack(side=tk.RIGHT, padx=(0, 12), pady=(6, 0))
        self.actualizar_estado_nube()

        # 2. Barra de búsqueda estilo píldora con ícono lupa, código de barras y badge F2
        search_bar = ctk.CTkFrame(
            self.frame_pos_left, height=46, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=14
        )
        search_bar.pack(fill=tk.X, pady=(0, 12))
        search_bar.pack_propagate(False)

        ico_search = cargar_icono_ctk("search", "muted", (18, 18))
        if ico_search:
            ctk.CTkLabel(search_bar, text="", image=ico_search).pack(side=tk.LEFT, padx=(14, 6))

        self.entry_busca_pos = ctk.CTkEntry(
            search_bar, font=("Segoe UI", 13),
            fg_color="transparent", border_width=0,
            text_color=T.TEXT_PRIMARY,
            placeholder_text="Buscar producto o escanear código",
            placeholder_text_color=T.TEXT_MUTED,
        )
        self.entry_busca_pos.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(2, 6), pady=4)
        self.entry_busca_pos.bind("<KeyRelease>", lambda e: self.pos_actualizar_lista_productos(self.entry_busca_pos.get()))
        self.entry_busca_pos.bind("<Return>", self.pos_on_busca_enter)

        ctk.CTkButton(
            search_bar, text="F2", width=36, height=30, corner_radius=8,
            fg_color=T.BADGE_KEY_BG, hover_color=T.NEUTRAL_HOVER,
            text_color=T.BADGE_KEY_TEXT, font=("Segoe UI", 11, "bold"),
            command=self._enfocar_buscador
        ).pack(side=tk.RIGHT, padx=(4, 10), pady=7)

        ico_barcode = cargar_icono_ctk("barcode", "auto", (18, 18))
        ctk.CTkButton(
            search_bar, text="" if ico_barcode else "||||", image=ico_barcode,
            width=36, height=30, corner_radius=8,
            fg_color=T.BADGE_KEY_BG, hover_color=T.NEUTRAL_HOVER,
            text_color=T.TEXT_PRIMARY, command=self._enfocar_buscador
        ).pack(side=tk.RIGHT, padx=2, pady=7)

        # 3. Barra de categorías en píldoras (★ Populares, Todas, Cervezas, Licores, Bebidas, Más ⌄)
        self.frame_cats = ctk.CTkFrame(self.frame_pos_left, fg_color="transparent")
        self.frame_cats.pack(fill=tk.X, pady=(0, 10))

        # 4. Contenedor principal del catálogo (cambia entre Tarjetas y Tabla)
        self.frame_catalogo_wrap = ctk.CTkFrame(self.frame_pos_left, fg_color="transparent")
        self.frame_catalogo_wrap.pack(fill=tk.BOTH, expand=True)

        # -- VISTA 1: TARJETAS VISUALES (3 COLUMNAS)
        self.frame_botonera = ctk.CTkScrollableFrame(
            self.frame_catalogo_wrap, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=("#D1D5DB", "#334155"),
            scrollbar_button_hover_color=("#9CA3AF", "#475569"),
        )
        for c in range(3):
            self.frame_botonera.columnconfigure(c, weight=1, uniform="prodcol")

        # -- VISTA 2: TABLA CLÁSICA CON PRECIO/NOTA/FOTO (accesible desde menú •••)
        self.frame_vista_tabla = ctk.CTkFrame(
            self.frame_catalogo_wrap, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=14
        )

        bar_tabla = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        bar_tabla.pack(fill=tk.X, padx=12, pady=(10, 4))
        ctk.CTkLabel(
            bar_tabla, text="Vista tabla clásica (edición de precio y cantidad)",
            font=("Segoe UI", 11, "bold"), text_color=T.TEXT_SECONDARY
        ).pack(side=tk.LEFT)
        self.btn_toggle_vista = ctk.CTkButton(
            bar_tabla, text="← Volver a tarjetas", width=132, height=28, corner_radius=8,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 10, "bold"),
            command=self.alternar_vista
        )
        self.btn_toggle_vista.pack(side=tk.RIGHT)

        columnas_prod = ("id", "codigo", "nombre", "precio", "stock")
        self.tabla_pos_prod = ttk.Treeview(self.frame_vista_tabla, columns=columnas_prod, show="headings")
        headers_prod = [("ID", 38), ("Ref", 82), ("Nombre", 180), ("Precio", 84), ("Stock", 60)]
        for col, (texto, ancho) in zip(columnas_prod, headers_prod):
            self.tabla_pos_prod.heading(col, text=texto)
            self.tabla_pos_prod.column(col, width=ancho, anchor=tk.CENTER if col != "nombre" else tk.W)
        self.tabla_pos_prod.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)
        self.tabla_pos_prod.bind("<<TreeviewSelect>>", self.pos_on_producto_select)
        self.tabla_pos_prod.bind("<Double-1>", lambda e: self.pos_agregar_al_carrito())

        frame_control_add = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        frame_control_add.pack(fill=tk.X, padx=12, pady=(4, 4))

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
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=32, corner_radius=8,
            command=self.pos_agregar_al_carrito
        ).grid(row=0, column=4, rowspan=2, padx=8, sticky=tk.NS)

        frame_pos_preview = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        frame_pos_preview.pack(fill=tk.X, padx=12, pady=(4, 10))
        frame_pos_img_container = ctk.CTkFrame(
            frame_pos_preview, fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG,
            border_width=1, width=160, height=78, corner_radius=8
        )
        frame_pos_img_container.pack(side=tk.LEFT)
        frame_pos_img_container.pack_propagate(False)
        self.lbl_pos_foto_preview = tk.Label(
            frame_pos_img_container, text="Sin foto", font=("Segoe UI", 9, "italic"),
            bg="#F1F3F5", fg="#94A3B8", compound="center"
        )
        self.lbl_pos_foto_preview.pack(expand=True, fill=tk.BOTH)

        # Mostrar tarjetas por defecto
        self.frame_botonera.pack(fill=tk.BOTH, expand=True)

        # Toast flotante ("✓ Producto agregado") — oculto hasta que se agregue un producto
        self.toast_frame = ctk.CTkFrame(
            self.frame_catalogo_wrap, height=40, corner_radius=20,
            fg_color=T.TOAST_BG, border_color=T.TOAST_BORDER, border_width=2
        )
        ico_check = cargar_icono_ctk("check_green", "solid", (18, 18))
        if ico_check:
            ctk.CTkLabel(self.toast_frame, text="", image=ico_check).pack(side=tk.LEFT, padx=(14, 6), pady=8)
        self.lbl_toast = ctk.CTkLabel(
            self.toast_frame, text="Producto agregado", font=("Segoe UI", 12, "bold"),
            text_color="#FFFFFF"
        )
        self.lbl_toast.pack(side=tk.LEFT, padx=(2, 16), pady=8)

    def _construir_panel_pedido(self):
        # 1. Encabezado "Pedido actual" + menú •••
        hdr_carro = ctk.CTkFrame(self.frame_pos_right, fg_color="transparent")
        hdr_carro.pack(fill=tk.X, padx=18, pady=(16, 10))

        ctk.CTkLabel(
            hdr_carro, text="Pedido actual", font=("Segoe UI", 18, "bold"),
            text_color=T.TEXT_PRIMARY, anchor="w"
        ).pack(side=tk.LEFT)

        self.btn_menu_pedido = ctk.CTkButton(
            hdr_carro, text="•••", width=34, height=30, corner_radius=8,
            fg_color="transparent", hover_color=T.SURFACE_SUBTLE,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 13, "bold"),
            command=self._abrir_menu_pedido
        )
        self.btn_menu_pedido.pack(side=tk.RIGHT)

        # 2. Selector de servicio: [ Mostrador ]  [ Enviar a mesa ]
        row_serv = ctk.CTkFrame(self.frame_pos_right, fg_color="transparent")
        row_serv.pack(fill=tk.X, padx=18, pady=(0, 10))
        row_serv.columnconfigure(0, weight=1)
        row_serv.columnconfigure(1, weight=1)

        ico_store = cargar_icono_ctk("store", "auto", (16, 16))
        ctk.CTkButton(
            row_serv, text=" Mostrador", image=ico_store, compound="left",
            height=38, corner_radius=10,
            fg_color=T.SURFACE_SUBTLE, hover_color=T.NEUTRAL_HOVER,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 12, "bold"),
            border_width=0, command=self._enfocar_buscador
        ).grid(row=0, column=0, sticky="ew", padx=(0, 5))

        ico_table = cargar_icono_ctk("table", "auto", (16, 16))
        ctk.CTkButton(
            row_serv, text=" Enviar a mesa", image=ico_table, compound="left",
            height=38, corner_radius=10,
            fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_STRONG, border_width=1,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 12, "bold"),
            command=self.enviar_carrito_a_mesa
        ).grid(row=0, column=1, sticky="ew", padx=(5, 0))

        # 3. Pie fijo inferior (se empaqueta desde abajo para que la lista de ítems use el espacio central)
        footer_wrap = ctk.CTkFrame(self.frame_pos_right, fg_color="transparent")
        footer_wrap.pack(side=tk.BOTTOM, fill=tk.X, padx=16, pady=(4, 16))

        # -- 3a. Fila Añadir nota | Dividir cuenta
        ctk.CTkFrame(footer_wrap, height=1, fg_color=T.BORDER_SUBTLE, corner_radius=0).pack(fill=tk.X, pady=(0, 6))

        row_actions = ctk.CTkFrame(footer_wrap, fg_color="transparent")
        row_actions.pack(fill=tk.X, pady=(0, 6))
        row_actions.columnconfigure(0, weight=1)
        row_actions.columnconfigure(1, weight=0)
        row_actions.columnconfigure(2, weight=1)

        ico_note = cargar_icono_ctk("note", "auto", (15, 15))
        ctk.CTkButton(
            row_actions, text=" Añadir nota", image=ico_note, compound="left",
            height=32, corner_radius=8, fg_color="transparent", hover_color=T.SURFACE_SUBTLE,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 11, "bold"),
            command=self._abrir_dialogo_nota
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

        ctk.CTkFrame(row_actions, width=1, height=18, fg_color=T.BORDER_SUBTLE, corner_radius=0).grid(row=0, column=1, padx=4)

        ico_split = cargar_icono_ctk("split", "auto", (15, 15))
        ctk.CTkButton(
            row_actions, text=" Dividir cuenta", image=ico_split, compound="left",
            height=32, corner_radius=8, fg_color="transparent", hover_color=T.SURFACE_SUBTLE,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 11, "bold"),
            command=self.pos_dividir_cuenta
        ).grid(row=0, column=2, sticky="ew", padx=(4, 0))

        # -- 3b. Tarjeta desplegable "Agregar cliente ⌄"
        self.cliente_card = ctk.CTkFrame(
            footer_wrap, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=11
        )
        self.cliente_card.pack(fill=tk.X, pady=(2, 6))

        ico_user = cargar_icono_ctk("user", "auto", (16, 16))
        self.btn_toggle_cliente = ctk.CTkButton(
            self.cliente_card, text="  Agregar cliente", image=ico_user, compound="left",
            anchor="w", height=36, corner_radius=10,
            fg_color="transparent", hover_color=T.SURFACE_SUBTLE,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 11, "bold"),
            command=self._alternar_panel_cliente
        )
        self.btn_toggle_cliente.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))

        self.lbl_cliente_chevron = ctk.CTkLabel(
            self.cliente_card, text="⌄", font=("Segoe UI", 14, "bold"),
            text_color=T.TEXT_MUTED, width=28
        )
        self.lbl_cliente_chevron.pack(side=tk.RIGHT, padx=(0, 6))
        self.lbl_cliente_chevron.bind("<Button-1>", lambda _e: self._alternar_panel_cliente())

        # Contenedor colapsable para inputs de cliente (mantiene atributos app.entry_cliente_*)
        self.frame_cliente_body = ctk.CTkFrame(
            footer_wrap, fg_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=10
        )
        cli_grid = ctk.CTkFrame(self.frame_cliente_body, fg_color="transparent")
        cli_grid.pack(fill=tk.X, padx=8, pady=6)
        cli_grid.columnconfigure(0, weight=1)
        cli_grid.columnconfigure(1, weight=1)

        c1 = ctk.CTkFrame(cli_grid, fg_color="transparent")
        c1.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        ctk.CTkLabel(c1, text="Nombre", font=("Segoe UI", 9, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W)
        self.app.entry_cliente_nombre = ctk.CTkEntry(
            c1, font=("Segoe UI", 10), height=28, corner_radius=6,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY
        )
        self.app.entry_cliente_nombre.pack(fill=tk.X)
        self.app.entry_cliente_nombre.bind("<KeyRelease>", lambda _e: self._refrescar_label_cliente())

        c2 = ctk.CTkFrame(cli_grid, fg_color="transparent")
        c2.grid(row=0, column=1, padx=(4, 0), sticky="ew")
        pais = self.app.config.get("pais_operacion", "Colombia") if self.app.config else "Colombia"
        self.app.lbl_cliente_identificacion = ctk.CTkLabel(
            c2, text=obtener_label_id_fiscal(pais), font=("Segoe UI", 9, "bold"), text_color=T.TEXT_MUTED
        )
        self.app.lbl_cliente_identificacion.pack(anchor=tk.W)
        self.app.entry_cliente_identificacion = ctk.CTkEntry(
            c2, font=("Segoe UI", 10), height=28, corner_radius=6,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY
        )
        self.app.entry_cliente_identificacion.pack(fill=tk.X)
        self.app.entry_cliente_identificacion.bind("<Return>", self.pos_buscar_cliente_por_id)
        self.app.entry_cliente_identificacion.bind("<FocusOut>", self.pos_buscar_cliente_por_id)

        # -- 3c. Botones [ Descuento ] y [ Propina ] + editor inline compacto
        self.row_adj = ctk.CTkFrame(footer_wrap, fg_color="transparent")
        self.row_adj.pack(fill=tk.X, pady=(0, 6))
        self.row_adj.columnconfigure(0, weight=1)
        self.row_adj.columnconfigure(1, weight=1)

        ico_tag = cargar_icono_ctk("tag", "auto", (15, 15))
        self.btn_descuento = ctk.CTkButton(
            self.row_adj, text=" Descuento", image=ico_tag, compound="left",
            height=36, corner_radius=11,
            fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 11, "bold"),
            command=lambda: self._alternar_ajuste("descuento")
        )
        self.btn_descuento.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        ico_tip = cargar_icono_ctk("tip", "auto", (15, 15))
        self.btn_propina = ctk.CTkButton(
            self.row_adj, text=" Propina", image=ico_tip, compound="left",
            height=36, corner_radius=11,
            fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=("Segoe UI", 11, "bold"),
            command=lambda: self._alternar_ajuste("propina")
        )
        self.btn_propina.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # Panel inline de edición de descuento / propina (oculto por defecto)
        self.frame_ajuste_inline = ctk.CTkFrame(
            footer_wrap, fg_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=10
        )
        self.lbl_ajuste_titulo = ctk.CTkLabel(
            self.frame_ajuste_inline, text="Descuento ($):", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY
        )
        self.lbl_ajuste_titulo.pack(side=tk.LEFT, padx=(10, 4), pady=6)

        # Entradas persistentes para compatibilidad total (empacadas dinámicamente según modo)
        self.entry_descuento = ctk.CTkEntry(
            self.frame_ajuste_inline, width=90, height=28, corner_radius=6,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            font=("Segoe UI", 11, "bold")
        )
        self.entry_descuento.insert(0, "0")
        self.entry_descuento.bind("<KeyRelease>", lambda _e: self.pos_actualizar_tabla_carrito())

        self.entry_propina = ctk.CTkEntry(
            self.frame_ajuste_inline, width=90, height=28, corner_radius=6,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            font=("Segoe UI", 11, "bold")
        )
        self.entry_propina.insert(0, "0")
        self.entry_propina.bind("<KeyRelease>", lambda _e: self.pos_actualizar_tabla_carrito())

        self.btn_propina_10 = ctk.CTkButton(
            self.frame_ajuste_inline, text="+10%", width=48, height=28, corner_radius=7,
            fg_color=T.ACCENT_SOFT_BG, hover_color=T.ACCENT_SOFT_HOVER,
            border_color=T.ACCENT_SOFT_BORDER, border_width=1,
            text_color=T.ACCENT_SOFT_TEXT, font=("Segoe UI", 10, "bold"),
            command=self.aplicar_propina_10
        )
        self.btn_ajuste_cero = ctk.CTkButton(
            self.frame_ajuste_inline, text="Quitar", width=52, height=28, corner_radius=7,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
            text_color=T.TEXT_MUTED, font=("Segoe UI", 10, "bold"),
            command=self._limpiar_ajuste_activo
        )

        # -- 3d. Sección "Método de pago" (3 tarjetas principales + chips Colombia)
        ctk.CTkLabel(
            footer_wrap, text="Método de pago", font=("Segoe UI", 12, "bold"),
            text_color=T.TEXT_PRIMARY, anchor="w"
        ).pack(fill=tk.X, pady=(4, 6))

        pay_main = ctk.CTkFrame(footer_wrap, fg_color="transparent")
        pay_main.pack(fill=tk.X, pady=(0, 5))
        for c in range(3):
            pay_main.columnconfigure(c, weight=1, uniform="paymain")

        principales = [
            ("Efectivo", "Efectivo", "cash"),
            ("Datáfono", "Tarjeta", "card"),
            ("Transferencia", "Transferencia", "transfer"),
        ]
        for idx, (clave, titulo, ico_nom) in enumerate(principales):
            ico = cargar_icono_ctk(ico_nom, "auto", (15, 15))
            btn = ctk.CTkButton(
                pay_main, text=f" {titulo}", image=ico, compound="left",
                height=38, corner_radius=10,
                font=("Segoe UI", 11, "bold"),
                command=lambda k=clave: self._seleccionar_metodo_pago(k)
            )
            btn.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 3, 0 if idx == 2 else 3))
            self._pay_buttons[clave] = btn

        pay_extra = ctk.CTkFrame(footer_wrap, fg_color="transparent")
        pay_extra.pack(fill=tk.X, pady=(0, 10))
        for c in range(4):
            pay_extra.columnconfigure(c, weight=1, uniform="payextra")

        for idx, clave in enumerate(("Nequi", "Daviplata", "Mixto", "Fiado")):
            btn = ctk.CTkButton(
                pay_extra, text=clave, height=26, corner_radius=8,
                font=("Segoe UI", 10, "bold"),
                command=lambda k=clave: self._seleccionar_metodo_pago(k)
            )
            btn.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 2, 0 if idx == 3 else 2))
            self._pay_buttons[clave] = btn

        self._refrescar_botones_pago()

        # -- 3e. Fila Total grande + Botón dorado Cobrar → [F12]
        row_tot = ctk.CTkFrame(footer_wrap, fg_color="transparent")
        row_tot.pack(fill=tk.X, pady=(2, 10))

        ctk.CTkLabel(
            row_tot, text="Total", font=("Segoe UI", 15, "bold"),
            text_color=T.TEXT_PRIMARY
        ).pack(side=tk.LEFT, anchor="s", pady=(0, 4))

        self.lbl_total_pos = ctk.CTkLabel(
            row_tot, text="$0", font=("Segoe UI", 26, "bold"),
            text_color=T.TEXT_PRIMARY
        )
        self.lbl_total_pos.pack(side=tk.RIGHT)

        # CTA Principal Dorado con insignia F12 integrada
        self.btn_cobrar_card = ctk.CTkFrame(
            footer_wrap, height=52, corner_radius=14,
            fg_color=T.PRIMARY_BG
        )
        self.btn_cobrar_card.pack(fill=tk.X)
        self.btn_cobrar_card.pack_propagate(False)

        badge_f12 = ctk.CTkFrame(
            self.btn_cobrar_card, width=44, height=28, corner_radius=8,
            fg_color="#D97706"
        )
        badge_f12.place(relx=0.96, rely=0.5, anchor="e")
        badge_f12.pack_propagate(False)
        lbl_f12 = ctk.CTkLabel(
            badge_f12, text="F12", font=("Segoe UI", 11, "bold"),
            text_color=T.PRIMARY_TEXT
        )
        lbl_f12.pack(expand=True)

        lbl_cobrar = ctk.CTkLabel(
            self.btn_cobrar_card, text="Cobrar  →", font=("Segoe UI", 16, "bold"),
            text_color=T.PRIMARY_TEXT
        )
        lbl_cobrar.place(relx=0.47, rely=0.5, anchor="center")

        def _hover_in(_e):
            self.btn_cobrar_card.configure(fg_color=T.PRIMARY_HOVER)

        def _hover_out(_e):
            self.btn_cobrar_card.configure(fg_color=T.PRIMARY_BG)

        for w in (self.btn_cobrar_card, lbl_cobrar, badge_f12, lbl_f12):
            w.bind("<Button-1>", lambda _e: self.pos_procesar_venta())
            w.bind("<Enter>", _hover_in)
            w.bind("<Leave>", _hover_out)

        # 4. Lista moderna scrolleable de ítems del pedido (ocupa el espacio central restante)
        self.frame_carro_items = ctk.CTkScrollableFrame(
            self.frame_pos_right, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=("#D1D5DB", "#334155"),
            scrollbar_button_hover_color=("#9CA3AF", "#475569"),
        )
        self.frame_carro_items.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 2))
        self.pos_actualizar_tabla_carrito()

    # ==========================================================
    # CONTROLES AUXILIARES DEL PANEL DERECHO
    # ==========================================================
    def _enfocar_buscador(self):
        self.entry_busca_pos.focus_set()
        self.entry_busca_pos.select_range(0, tk.END)

    def _abrir_menu_pedido(self):
        menu = tk.Menu(self.frame_pos_right, tearoff=0)
        menu.add_command(
            label="Cambiar a vista Tabla" if self.modo_vista == "botonera" else "Cambiar a vista Tarjetas",
            command=self.alternar_vista,
        )
        menu.add_command(label="Registrar cortesía (PIN Admin)", command=self.pos_registrar_cortesia)
        menu.add_separator()
        menu.add_command(label="Vaciar pedido actual", command=self.pos_vaciar_carrito)
        try:
            x = self.btn_menu_pedido.winfo_rootx() - 120
            y = self.btn_menu_pedido.winfo_rooty() + self.btn_menu_pedido.winfo_height() + 4
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _alternar_panel_cliente(self):
        self._cliente_expandido = not self._cliente_expandido
        if self._cliente_expandido:
            self.frame_cliente_body.pack(fill=tk.X, pady=(0, 6), after=self.cliente_card)
            self.lbl_cliente_chevron.configure(text="⌃")
            self.app.entry_cliente_nombre.focus_set()
        else:
            self.frame_cliente_body.pack_forget()
            self.lbl_cliente_chevron.configure(text="⌄")

    def _refrescar_label_cliente(self):
        nom = self.app.entry_cliente_nombre.get().strip()
        if nom:
            corto = (nom[:20] + "…") if len(nom) > 21 else nom
            self.btn_toggle_cliente.configure(text=f"  {corto}")
        else:
            self.btn_toggle_cliente.configure(text="  Agregar cliente")

    def _alternar_ajuste(self, tipo):
        if self._panel_ajuste_activo == tipo:
            self._panel_ajuste_activo = None
            self.frame_ajuste_inline.pack_forget()
            return

        self._panel_ajuste_activo = tipo
        self.entry_descuento.pack_forget()
        self.entry_propina.pack_forget()
        self.btn_propina_10.pack_forget()
        self.btn_ajuste_cero.pack_forget()

        if tipo == "descuento":
            self.lbl_ajuste_titulo.configure(text="Descuento ($):")
            self.entry_descuento.pack(side=tk.LEFT, padx=4, pady=6)
            self.btn_ajuste_cero.pack(side=tk.RIGHT, padx=(4, 8), pady=6)
            self.frame_ajuste_inline.pack(fill=tk.X, pady=(0, 6), after=self.row_adj)
            self.entry_descuento.focus_set()
            self.entry_descuento.select_range(0, tk.END)
        else:
            self.lbl_ajuste_titulo.configure(text="Propina ($):")
            self.entry_propina.pack(side=tk.LEFT, padx=4, pady=6)
            self.btn_propina_10.pack(side=tk.LEFT, padx=4, pady=6)
            self.btn_ajuste_cero.pack(side=tk.RIGHT, padx=(4, 8), pady=6)
            self.frame_ajuste_inline.pack(fill=tk.X, pady=(0, 6), after=self.row_adj)
            self.entry_propina.focus_set()
            self.entry_propina.select_range(0, tk.END)

    def _limpiar_ajuste_activo(self):
        if self._panel_ajuste_activo == "descuento":
            self.entry_descuento.delete(0, tk.END)
            self.entry_descuento.insert(0, "0")
        elif self._panel_ajuste_activo == "propina":
            self.entry_propina.delete(0, tk.END)
            self.entry_propina.insert(0, "0")
        self._panel_ajuste_activo = None
        self.frame_ajuste_inline.pack_forget()
        self.pos_actualizar_tabla_carrito()

    def _seleccionar_metodo_pago(self, metodo):
        if metodo not in database.METODOS_PAGO:
            metodo = "Efectivo"
        self.metodo_pago_actual = metodo
        self._refrescar_botones_pago()

    def _refrescar_botones_pago(self):
        for clave, btn in self._pay_buttons.items():
            activo = (clave == self.metodo_pago_actual)
            if activo:
                btn.configure(
                    fg_color=T.PAY_ACTIVE_BG,
                    hover_color=T.PAY_ACTIVE_BG,
                    border_color=T.PAY_ACTIVE_BORDER,
                    border_width=2,
                    text_color=T.PAY_ACTIVE_TEXT,
                )
            else:
                btn.configure(
                    fg_color=T.SURFACE_BG,
                    hover_color=T.SURFACE_SUBTLE,
                    border_color=T.BORDER_SUBTLE,
                    border_width=1,
                    text_color=T.TEXT_PRIMARY if clave in ("Efectivo", "Datáfono", "Transferencia") else T.TEXT_SECONDARY,
                )

    def _abrir_dialogo_nota(self):
        if self.app.carrito:
            objetivo = self.app.carrito[-1]
            actual = objetivo.get("nota", "")
            nota = simpledialog.askstring(
                "Añadir nota al producto",
                f"Nota para '{objetivo['nombre']}' (ej: bien fría, sin hielo, limón aparte):",
                initialvalue=actual,
                parent=self.tab,
            )
            if nota is not None:
                objetivo["nota"] = nota.strip()
                self.pos_actualizar_tabla_carrito()
        else:
            nota = simpledialog.askstring(
                "Nota rápida",
                "Escribe una nota para el próximo producto que agregues:",
                initialvalue=self._nota_proxima,
                parent=self.tab,
            )
            if nota is not None:
                self._nota_proxima = nota.strip()

    def _mostrar_toast(self, texto="Producto agregado"):
        try:
            if self._toast_after_id:
                self.app.root.after_cancel(self._toast_after_id)
                self._toast_after_id = None
            self.lbl_toast.configure(text=texto)
            self.toast_frame.place(relx=0.5, rely=0.96, anchor="s")
            self.toast_frame.lift()
            self._toast_after_id = self.app.root.after(1600, self._ocultar_toast)
        except Exception:
            pass

    def _ocultar_toast(self):
        self._toast_after_id = None
        try:
            self.toast_frame.place_forget()
        except Exception:
            pass

    # ==========================================================
    # CATEGORÍAS Y CATÁLOGO VISUAL
    # ==========================================================
    def alternar_vista(self):
        if self.modo_vista == "botonera":
            self.modo_vista = "tabla"
            self.frame_botonera.pack_forget()
            self.frame_vista_tabla.pack(fill=tk.BOTH, expand=True)
            self.btn_toggle_vista.configure(text="← Volver a tarjetas")
        else:
            self.modo_vista = "botonera"
            self.frame_vista_tabla.pack_forget()
            self.frame_botonera.pack(fill=tk.BOTH, expand=True)
        self.pos_actualizar_lista_productos(self.entry_busca_pos.get())

    def actualizar_categorias_rapidas(self):
        for w in self.frame_cats.winfo_children():
            w.destroy()

        db_cats = [c[1] for c in database.obtener_categorias()]
        visibles = ["Populares", "Todas"] + db_cats[:3]
        ocultas = db_cats[3:]

        # Si el usuario eligió una categoría de "Más ⌄", mostrarla visible en la barra
        if self.categoria_activa not in visibles and self.categoria_activa in ocultas:
            visibles = ["Populares", "Todas"] + db_cats[:2] + [self.categoria_activa]
            ocultas = [c for c in db_cats if c not in visibles]

        ico_star = cargar_icono_ctk("star_gold", "solid", (15, 15))

        for cat_nom in visibles:
            activa = (cat_nom == self.categoria_activa)
            es_pop = (cat_nom == "Populares")
            label_corto = (cat_nom[:14] + "…") if len(cat_nom) > 15 else cat_nom
            ctk.CTkButton(
                self.frame_cats,
                text=f" {label_corto} " if (es_pop and ico_star) else f"  {label_corto}  ",
                image=ico_star if es_pop else None,
                compound="left",
                height=35,
                width=24,
                corner_radius=18,
                font=("Segoe UI", 12, "bold"),
                fg_color=T.ACTIVE_BG if activa else T.NEUTRAL_BG,
                hover_color=T.ACTIVE_HOVER if activa else T.NEUTRAL_HOVER,
                text_color=T.ACTIVE_TEXT if activa else T.TEXT_PRIMARY,
                border_width=0,
                command=lambda cn=cat_nom: self._seleccionar_categoria(cn),
            ).pack(side=tk.LEFT, padx=(0, 7))

        if ocultas:
            btn_mas = ctk.CTkButton(
                self.frame_cats, text="  Más ⌄  ", height=35, width=74, corner_radius=18,
                font=("Segoe UI", 12, "bold"),
                fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
                text_color=T.TEXT_PRIMARY, border_width=0,
            )
            btn_mas.configure(command=lambda b=btn_mas, o=ocultas: self._abrir_menu_mas_categorias(b, o))
            btn_mas.pack(side=tk.LEFT, padx=(0, 4))

    def _abrir_menu_mas_categorias(self, boton, categorias_extra):
        menu = tk.Menu(self.frame_cats, tearoff=0)
        for cat in categorias_extra:
            menu.add_command(label=cat, command=lambda c=cat: self._seleccionar_categoria(c))
        try:
            menu.tk_popup(boton.winfo_rootx(), boton.winfo_rooty() + boton.winfo_height() + 4)
        finally:
            menu.grab_release()

    def _seleccionar_categoria(self, cat_nom):
        self.categoria_activa = cat_nom
        self.actualizar_categorias_rapidas()
        self.pos_actualizar_lista_productos(self.entry_busca_pos.get())

    def _cargar_botonera(self, filtro=""):
        for w in self.frame_botonera.winfo_children():
            w.destroy()

        if filtro.strip():
            prods = database.obtener_productos(filtro.strip())[:30]
            lista = [
                (
                    p[0], p[1] or "", p[2], p[3] or "", float(p[5]), int(p[6]),
                    int(p[7] or 5), p[9] or "", p[10] if len(p) > 10 else 0,
                    p[11] if len(p) > 11 else ""
                )
                for p in prods
            ]
        elif self.categoria_activa in ("Populares", "⭐ Populares"):
            prods = database.obtener_productos_rapidos(limite=24)
            lista = [
                (
                    p[0], p[1] or "", p[2], p[3] or "", float(p[4]), int(p[5]),
                    int(p[10]) if len(p) > 10 else 5,
                    p[9] if len(p) > 9 else "",
                    int(p[6]),
                    p[8] if len(p) > 8 else "",
                )
                for p in prods
            ]
        else:
            prods = database.obtener_productos("", categoria=self.categoria_activa)[:36]
            lista = [
                (
                    p[0], p[1] or "", p[2], p[3] or "", float(p[5]), int(p[6]),
                    int(p[7] or 5), p[9] or "", p[10] if len(p) > 10 else 0,
                    p[11] if len(p) > 11 else ""
                )
                for p in prods
            ]

        if not lista:
            ctk.CTkLabel(
                self.frame_botonera,
                text="No hay productos en esta vista.\nVe a Inventario para cargar el catálogo o crear productos.",
                font=("Segoe UI", 12, "italic"), text_color=T.TEXT_MUTED, justify=tk.CENTER
            ).grid(row=0, column=0, columnspan=3, pady=48)
            return

        for idx, item_data in enumerate(lista):
            pid, cod, nom, cat, precio, stock, stock_min, unidad, es_combo, img_ruta = item_data
            r = idx // 3
            c = idx % 3
            stock_real = database.obtener_stock_disponible_producto(pid) if es_combo else stock
            sin_stock = stock_real <= 0
            stock_bajo = (not sin_stock) and (stock_real <= max(stock_min, 6))
            recien_agregado = (pid == self._ultimo_producto_id) and (not sin_stock)

            nom_limpio, presentacion = separar_nombre_presentacion(nom, unidad, es_combo)
            if len(nom_limpio) > 30:
                nom_limpio = nom_limpio[:29].rstrip() + "…"

            if sin_stock:
                card_bg = T.DANGER_SOFT_BG
                card_bd = T.DANGER_SOFT_BORDER
                bd_w = 1
            elif recien_agregado:
                card_bg = T.HIGHLIGHT_BG
                card_bd = T.HIGHLIGHT_BORDER
                bd_w = 2
            else:
                card_bg = T.SURFACE_BG
                card_bd = T.BORDER_SUBTLE
                bd_w = 1

            card = ctk.CTkFrame(
                self.frame_botonera, height=136, corner_radius=16,
                fg_color=card_bg, border_color=card_bd, border_width=bd_w
            )
            card.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
            card.pack_propagate(False)

            # Columna izquierda: ilustración o foto real del producto
            img_wrap = ctk.CTkFrame(card, width=66, fg_color="transparent")
            img_wrap.pack(side=tk.LEFT, fill=tk.Y, padx=(8, 4), pady=8)
            img_wrap.pack_propagate(False)

            prod_img = cargar_imagen_producto_ctk(img_ruta, nom, cat, es_combo, tamano=(54, 96))
            lbl_img = ctk.CTkLabel(img_wrap, text="" if prod_img else "•", image=prod_img, text_color=T.TEXT_MUTED)
            lbl_img.pack(expand=True)

            # Columna derecha: nombre, presentación, stock y precio + botón (+)
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(2, 10), pady=(10, 9))

            lbl_nom = ctk.CTkLabel(
                info, text=nom_limpio, font=("Segoe UI", 12, "bold"),
                text_color=T.DANGER_TEXT if sin_stock else T.TEXT_PRIMARY,
                anchor="w", justify=tk.LEFT, wraplength=130
            )
            lbl_nom.pack(fill=tk.X, anchor="w")

            lbl_pres = ctk.CTkLabel(
                info, text=presentacion, font=("Segoe UI", 10),
                text_color=T.TEXT_MUTED, anchor="w"
            )
            lbl_pres.pack(fill=tk.X, anchor="w")

            if sin_stock:
                stock_txt = "● Agotado"
                stock_col = T.DANGER_TEXT
            elif stock_bajo:
                stock_txt = f"● Stock: {stock_real}"
                stock_col = T.WARNING_TEXT
            else:
                stock_txt = f"● Stock: {stock_real}"
                stock_col = T.SUCCESS_TEXT

            lbl_stock = ctk.CTkLabel(
                info, text=stock_txt, font=("Segoe UI", 10, "bold"),
                text_color=stock_col, anchor="w"
            )
            lbl_stock.pack(fill=tk.X, anchor="w", pady=(1, 0))

            row_bottom = ctk.CTkFrame(info, fg_color="transparent")
            row_bottom.pack(side=tk.BOTTOM, fill=tk.X)

            lbl_precio = ctk.CTkLabel(
                row_bottom, text=_fmt_cop(precio), font=("Segoe UI", 14, "bold"),
                text_color=T.DANGER_TEXT if sin_stock else T.TEXT_PRIMARY, anchor="w"
            )
            lbl_precio.pack(side=tk.LEFT, anchor="s")

            payload = (pid, cod, nom, precio, img_ruta, cat, es_combo)

            btn_plus = ctk.CTkButton(
                row_bottom, text="+", width=30, height=30, corner_radius=15,
                font=("Segoe UI", 15, "bold"),
                fg_color=T.PRIMARY_BG if recien_agregado else T.NEUTRAL_BG,
                hover_color=T.PRIMARY_HOVER if recien_agregado else T.PRIMARY_BG,
                text_color=T.PRIMARY_TEXT if recien_agregado else T.TEXT_PRIMARY,
                state="disabled" if sin_stock else "normal",
                command=lambda p=payload: self._agregar_rapido_click(*p),
            )
            btn_plus.pack(side=tk.RIGHT)

            if not sin_stock:
                def _on_card_click(_e, p=payload):
                    self._agregar_rapido_click(*p)

                for w in (card, img_wrap, lbl_img, info, lbl_nom, lbl_pres, lbl_stock, row_bottom, lbl_precio):
                    w.bind("<Button-1>", _on_card_click)

    def _agregar_rapido_click(self, pid, codigo, nombre, precio, imagen_ruta="", categoria="", es_combo=0):
        nota = self._nota_proxima
        self._nota_proxima = ""
        ok = self._agregar_item_directo(
            pid, codigo, nombre, float(precio), 1, nota,
            imagen_ruta=imagen_ruta, categoria=categoria, es_combo=es_combo
        )
        if ok:
            self._ultimo_producto_id = pid
            self._mostrar_toast("Producto agregado")
            if self.modo_vista == "botonera":
                self._cargar_botonera(self.entry_busca_pos.get())

    def _agregar_item_directo(
        self, p_id, p_codigo, p_nombre, precio_venta, cantidad=1, nota="",
        imagen_ruta="", categoria="", es_combo=0
    ):
        stock_disp = database.obtener_stock_disponible_producto(p_id)
        stock_en_carrito = sum(item["cantidad"] for item in self.app.carrito if item["id"] == p_id)
        if stock_en_carrito + cantidad > stock_disp:
            messagebox.showwarning(
                "Sin stock suficiente",
                f"No puedes agregar esa cantidad de '{p_nombre}'. Stock disponible: {stock_disp}"
            )
            return False

        carrito_item = next(
            (item for item in self.app.carrito
             if item["id"] == p_id and item.get("nota", "") == nota and item["precio"] == precio_venta),
            None
        )
        if carrito_item:
            carrito_item["cantidad"] += cantidad
            if imagen_ruta and not carrito_item.get("imagen_ruta"):
                carrito_item["imagen_ruta"] = imagen_ruta
        else:
            self.app.carrito.append({
                "id": p_id,
                "codigo": p_codigo,
                "nombre": p_nombre,
                "precio": precio_venta,
                "cantidad": cantidad,
                "nota": nota,
                "imagen_ruta": imagen_ruta,
                "categoria": categoria,
                "es_combo": es_combo,
            })
        self._ultimo_carro_clave = (p_id, nota, precio_venta)
        self.pos_actualizar_tabla_carrito()
        return True

    # ==========================================================
    # ACTUALIZACIÓN DEL CARRITO MODERNO ("PEDIDO ACTUAL")
    # ==========================================================
    def pos_actualizar_tabla_carrito(self):
        for w in self.frame_carro_items.winfo_children():
            w.destroy()

        total_acumulado = 0.0

        if not self.app.carrito:
            empty_box = ctk.CTkFrame(self.frame_carro_items, fg_color="transparent")
            empty_box.pack(expand=True, fill=tk.BOTH, pady=36)
            ctk.CTkLabel(
                empty_box,
                text="Tu pedido está vacío\nHaz clic en un producto o escanea su código",
                font=("Segoe UI", 11), text_color=T.TEXT_MUTED, justify=tk.CENTER
            ).pack(expand=True)
        else:
            for idx, item in enumerate(self.app.carrito):
                total_item = item["precio"] * item["cantidad"]
                total_acumulado += total_item
                clave = (item["id"], item.get("nota", ""), item["precio"])
                es_ultimo = (clave == self._ultimo_carro_clave)

                row_bg = T.HIGHLIGHT_BG if es_ultimo else "transparent"
                row_bd = T.HIGHLIGHT_BORDER if es_ultimo else T.SURFACE_BG

                row = ctk.CTkFrame(
                    self.frame_carro_items, corner_radius=12,
                    fg_color=row_bg, border_color=row_bd, border_width=1 if es_ultimo else 0
                )
                row.pack(fill=tk.X, padx=4, pady=3)

                # Miniatura del producto
                thumb = cargar_imagen_producto_ctk(
                    item.get("imagen_ruta", ""), item["nombre"],
                    item.get("categoria", ""), item.get("es_combo", 0),
                    tamano=(28, 40)
                )
                ctk.CTkLabel(row, text="" if thumb else "•", image=thumb, width=32).pack(side=tk.LEFT, padx=(6, 6), pady=6)

                # Subtotal a la derecha (se empaqueta antes del medio para garantizar alineación)
                ctk.CTkLabel(
                    row, text=_fmt_cop(total_item), font=("Segoe UI", 12, "bold"),
                    text_color=T.TEXT_PRIMARY, width=72, anchor="e"
                ).pack(side=tk.RIGHT, padx=(4, 8))

                # Stepper compacto (- qty +)
                stepper = ctk.CTkFrame(
                    row, height=30, corner_radius=9,
                    fg_color=T.SURFACE_BG if es_ultimo else T.SURFACE_SUBTLE,
                    border_color=T.BORDER_SUBTLE, border_width=1
                )
                stepper.pack(side=tk.RIGHT, padx=4, pady=8)

                ctk.CTkButton(
                    stepper, text="−", width=24, height=24, corner_radius=6,
                    fg_color="transparent", hover_color=T.DANGER_SOFT_BG,
                    text_color=T.TEXT_PRIMARY, font=("Segoe UI", 12, "bold"),
                    command=lambda i=idx: self._ajustar_item_por_indice(i, -1)
                ).pack(side=tk.LEFT, padx=(2, 0), pady=2)

                ctk.CTkLabel(
                    stepper, text=str(item["cantidad"]), width=22,
                    font=("Segoe UI", 11, "bold"), text_color=T.TEXT_PRIMARY
                ).pack(side=tk.LEFT)

                ctk.CTkButton(
                    stepper, text="+", width=24, height=24, corner_radius=6,
                    fg_color="transparent", hover_color=T.ACCENT_SOFT_BG,
                    text_color=T.TEXT_PRIMARY, font=("Segoe UI", 12, "bold"),
                    command=lambda i=idx: self._ajustar_item_por_indice(i, 1)
                ).pack(side=tk.LEFT, padx=(0, 2), pady=2)

                # Nombre + precio unitario (+ badge +1 si recién agregado)
                mid = ctk.CTkFrame(row, fg_color="transparent")
                mid.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, pady=6)

                nom_limpio, _pres = separar_nombre_presentacion(item["nombre"], "", item.get("es_combo", 0))
                nom_corto = (nom_limpio[:19] + "…") if len(nom_limpio) > 20 else nom_limpio

                top_mid = ctk.CTkFrame(mid, fg_color="transparent")
                top_mid.pack(fill=tk.X)
                ctk.CTkLabel(
                    top_mid, text=nom_corto, font=("Segoe UI", 11, "bold"),
                    text_color=T.TEXT_PRIMARY, anchor="w"
                ).pack(side=tk.LEFT)

                if es_ultimo:
                    pill = ctk.CTkFrame(top_mid, corner_radius=7, fg_color=T.PRIMARY_BG, height=18)
                    pill.pack(side=tk.LEFT, padx=(5, 0))
                    ctk.CTkLabel(
                        pill, text="+1", font=("Segoe UI", 9, "bold"),
                        text_color="#FFFFFF"
                    ).pack(padx=5)

                sub_txt = f"{_fmt_cop(item['precio'])} c/u"
                if item.get("nota"):
                    nota_corta = (item["nota"][:18] + "…") if len(item["nota"]) > 19 else item["nota"]
                    sub_txt += f" · {nota_corta}"
                ctk.CTkLabel(
                    mid, text=sub_txt, font=("Segoe UI", 10),
                    text_color=T.TEXT_MUTED, anchor="w"
                ).pack(fill=tk.X)

                if idx < len(self.app.carrito) - 1 and not es_ultimo:
                    ctk.CTkFrame(self.frame_carro_items, height=1, fg_color=T.BORDER_SUBTLE, corner_radius=0).pack(
                        fill=tk.X, padx=10
                    )

        try:
            desc = max(0.0, float((self.entry_descuento.get() or "0").replace(",", "").replace(".", "")))
            prop = max(0.0, float((self.entry_propina.get() or "0").replace(",", "").replace(".", "")))
        except ValueError:
            desc, prop = 0.0, 0.0

        # Reflejar montos aplicados en los botones Descuento / Propina
        if desc > 0:
            self.btn_descuento.configure(
                text=f" Desc -{_fmt_cop(desc)}",
                fg_color=T.PAY_ACTIVE_BG, border_color=T.PAY_ACTIVE_BORDER, text_color=T.PAY_ACTIVE_TEXT
            )
        else:
            self.btn_descuento.configure(
                text=" Descuento",
                fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, text_color=T.TEXT_PRIMARY
            )

        if prop > 0:
            self.btn_propina.configure(
                text=f" Prop +{_fmt_cop(prop)}",
                fg_color=T.PAY_ACTIVE_BG, border_color=T.PAY_ACTIVE_BORDER, text_color=T.PAY_ACTIVE_TEXT
            )
        else:
            self.btn_propina.configure(
                text=" Propina",
                fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, text_color=T.TEXT_PRIMARY
            )

        total_final = max(0.0, total_acumulado - desc) + prop
        self.lbl_total_pos.configure(text=_fmt_cop(total_final))
        return total_final

    def _ajustar_item_por_indice(self, idx, delta):
        if not (0 <= idx < len(self.app.carrito)):
            return
        item = self.app.carrito[idx]
        nueva = item["cantidad"] + delta
        if nueva <= 0:
            self.app.carrito.pop(idx)
            if not self.app.carrito:
                self._ultimo_carro_clave = None
                self._ultimo_producto_id = None
        else:
            disp = database.obtener_stock_disponible_producto(item["id"])
            en_otros = sum(x["cantidad"] for j, x in enumerate(self.app.carrito) if x["id"] == item["id"] and j != idx)
            if en_otros + nueva > disp:
                messagebox.showwarning("Sin stock", f"Stock máximo disponible: {disp}")
                return
            item["cantidad"] = nueva
            self._ultimo_carro_clave = (item["id"], item.get("nota", ""), item["precio"])
        self.pos_actualizar_tabla_carrito()

    def aplicar_propina_10(self):
        sub = sum(item["precio"] * item["cantidad"] for item in self.app.carrito)
        pct = float((self.app.config or {}).get("propina_porcentaje", 10.0))
        prop = round(sub * (pct / 100.0))
        self.entry_propina.delete(0, tk.END)
        self.entry_propina.insert(0, f"{prop:.0f}")
        self.pos_actualizar_tabla_carrito()

    def pos_vaciar_carrito(self):
        if self.app.carrito and messagebox.askyesno("Vaciar Pedido", "¿Limpiar todos los productos del pedido actual?"):
            self.app.carrito = []
            self._ultimo_carro_clave = None
            self._ultimo_producto_id = None
            self.pos_actualizar_tabla_carrito()
            if self.modo_vista == "botonera":
                self._cargar_botonera(self.entry_busca_pos.get())

    # ==========================================================
    # BÚSQUEDA, TABLA CLÁSICA, MESAS, CLIENTE Y COBRO
    # ==========================================================
    def pos_buscar_cliente_por_id(self, event=None):
        identificacion = self.app.entry_cliente_identificacion.get().strip()
        if not identificacion:
            return
        cliente = database.buscar_cliente_por_identificacion(identificacion)
        if cliente:
            self.app.entry_cliente_nombre.delete(0, tk.END)
            self.app.entry_cliente_nombre.insert(0, cliente[1])
            self._refrescar_label_cliente()

    def actualizar_estado_nube(self):
        try:
            from utils import sync
            estado = sync.estado_sincronizacion
            if estado == "Sincronizado":
                self.lbl_estado_nube.configure(text=f"Nube OK ({sync.ultimo_intento})", text_color=T.SUCCESS_TEXT)
            elif estado == "Sincronizando...":
                self.lbl_estado_nube.configure(text="Sincronizando...", text_color=T.WARNING_TEXT)
            elif estado == "Error de conexión":
                self.lbl_estado_nube.configure(text="Error Nube", text_color=T.DANGER_TEXT)
            else:
                self.lbl_estado_nube.configure(text="")
            self.app.root.after(5000, self.actualizar_estado_nube)
        except (tk.TclError, RuntimeError):
            pass

    def pos_actualizar_lista_productos(self, filtro=""):
        if self.modo_vista == "botonera":
            self._cargar_botonera(filtro)
        for item in self.tabla_pos_prod.get_children():
            self.tabla_pos_prod.delete(item)
        cat = None if (filtro.strip() or self.categoria_activa in ("Populares", "⭐ Populares", "Todas")) else self.categoria_activa
        productos = database.obtener_productos(filtro, categoria=cat)
        for p in productos:
            es_combo = p[10] if len(p) > 10 else 0
            stock_disp = database.obtener_stock_disponible_producto(p[0]) if es_combo else p[6]
            self.tabla_pos_prod.insert("", tk.END, values=(p[0], p[1] or "---", p[2], _fmt_cop(p[5]), stock_disp))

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
                    self.app.actualizar_vista_previa_label(self.lbl_pos_foto_preview, res[2], (150, 72))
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

        if precio_venta < self.app.selected_sell_price and hasattr(self.app, "es_admin") and not self.app.es_admin():
            ok_adm, _ = self.app.solicitar_autorizacion_admin(
                f"Rebajar precio de {_fmt_cop(self.app.selected_sell_price)} a {_fmt_cop(precio_venta)} requiere autorización de Administrador."
            )
            if not ok_adm:
                return

        if precio_venta < self.app.selected_cost_price:
            if not messagebox.askyesno(
                "⚠️ Advertencia de Pérdidas",
                f"El precio ({_fmt_cop(precio_venta)}) es menor al costo ({_fmt_cop(self.app.selected_cost_price)}).\n¿Continuar de todas formas?"
            ):
                return

        item_sel = self.tabla_pos_prod.item(seleccion[0])["values"]
        nota = self.entry_nota_pos.get().strip()
        if self._agregar_item_directo(int(item_sel[0]), item_sel[1], item_sel[2], precio_venta, cantidad, nota):
            self.entry_cant_pos.delete(0, tk.END)
            self.entry_cant_pos.insert(0, "1")
            self.entry_nota_pos.delete(0, tk.END)
            self._mostrar_toast("Producto agregado")

    def enviar_carrito_a_mesa(self):
        """Transfiere los productos del pedido de mostrador a una Mesa o Barra abierta."""
        if not self.app.carrito:
            messagebox.showwarning("Pedido vacío", "Agrega productos primero para enviarlos a una mesa.")
            return

        mesas = database.obtener_mesas()
        if not mesas:
            messagebox.showinfo("Mesas", "No hay mesas configuradas.")
            return

        win = ctk.CTkToplevel(self.app.root)
        win.title("Enviar Pedido a Mesa / Cuenta")
        win.geometry("360x220")
        win.configure(fg_color=T.CANVAS_BG)
        win.grab_set()

        ctk.CTkLabel(
            win, text="Selecciona Mesa / Barra / Domicilio:",
            font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY
        ).pack(pady=14)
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
                ok, msg = database.agregar_item_mesa(
                    mesa_id, item["id"], item["codigo"], item["nombre"],
                    item["precio"], item["cantidad"], item.get("nota", "")
                )
                if not ok:
                    messagebox.showwarning("Atención", msg, parent=win)
                    return
            self.app.carrito = []
            self._ultimo_carro_clave = None
            self._ultimo_producto_id = None
            self.pos_actualizar_tabla_carrito()
            win.destroy()
            messagebox.showinfo("Enviado", f"Productos cargados a {combo.get().split(' - ')[1]}.")
            if hasattr(self.app, "mesas_controller"):
                self.app.mesas_controller.seleccionar_mesa(mesa_id)
                self.app.notebook.set(" 🍻 Mesas y Barra ")
                self.app.on_tab_changed()

        ctk.CTkButton(
            win, text="Cargar a Cuenta", fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER,
            text_color=T.PRIMARY_TEXT, height=38, corner_radius=10,
            font=("Segoe UI", 12, "bold"), command=confirmar
        ).pack(pady=16)

    def pos_dividir_cuenta(self):
        total = self.pos_actualizar_tabla_carrito()
        if total <= 0:
            messagebox.showinfo("Dividir cuenta", "Agrega productos al pedido para dividir la cuenta.")
            return
        personas = simpledialog.askinteger(
            "Dividir Cuenta", "¿Entre cuántas personas se dividirá la cuenta?",
            minvalue=2, maxvalue=50, parent=self.tab
        )
        if personas:
            por_persona = total / personas
            messagebox.showinfo(
                "División de Cuenta",
                f"Total: {_fmt_cop(total)}\nDividido entre {personas} personas:\n\nCada uno paga: {_fmt_cop(por_persona)}"
            )

    def pos_registrar_cortesia(self):
        if not self.app.carrito:
            messagebox.showwarning("Pedido vacío", "No hay productos para registrar cortesía.")
            return
        ok_adm, admin_user = self.app.solicitar_autorizacion_admin(
            "Registrar una cortesía ($0) requiere autorización de Administrador."
        )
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
            messagebox.showwarning("Pedido vacío", "No hay productos en el pedido para cobrar.")
            return

        try:
            descuento = float((self.entry_descuento.get() or "0").replace(",", "").replace(".", ""))
            propina = float((self.entry_propina.get() or "0").replace(",", "").replace(".", ""))
        except ValueError:
            descuento, propina = 0.0, 0.0

        cli_nom = self.app.entry_cliente_nombre.get().strip()
        cli_id = self.app.entry_cliente_identificacion.get().strip()

        exito, _res = mostrar_modal_cobro(
            self.app,
            items=list(self.app.carrito),
            metodo_inicial=self.metodo_pago_actual,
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
        self._ultimo_carro_clave = None
        self._ultimo_producto_id = None
        self._nota_proxima = ""
        self.entry_descuento.delete(0, tk.END)
        self.entry_descuento.insert(0, "0")
        self.entry_propina.delete(0, tk.END)
        self.entry_propina.insert(0, "0")
        self._panel_ajuste_activo = None
        self.frame_ajuste_inline.pack_forget()
        self._seleccionar_metodo_pago("Efectivo")
        self.app.entry_cliente_nombre.delete(0, tk.END)
        self.app.entry_cliente_identificacion.delete(0, tk.END)
        self._refrescar_label_cliente()
        if self._cliente_expandido:
            self._alternar_panel_cliente()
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
        exacto = next((p for p in prods if str(p[1] or "").strip().lower() == busqueda.lower()), None)
        elegido = exacto or (prods[0] if len(prods) == 1 else None)
        if elegido:
            img_r = elegido[11] if len(elegido) > 11 else ""
            es_c = elegido[10] if len(elegido) > 10 else 0
            self._agregar_rapido_click(elegido[0], elegido[1] or "", elegido[2], float(elegido[5]), img_r, elegido[3] or "", es_c)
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
