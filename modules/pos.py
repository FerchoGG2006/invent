"""
Módulo de Venta Rápida (Mostrador) adaptado a Estancos y Resto-bares según tokens.json:
- Catálogo visual responsivo (3 o 2 columnas) con foto real o ilustración de categoría,
  presentación, umbrales reales de stock del negocio, tooltip de nombre completo y botón +
- Buscador unificado con lector de código de barras (Enter), atajo F2 y vista Tabla clásica
- Toast flotante agrupado para escaneos rápidos y resaltado breve con insignia +1 (contraste onGold)
- Panel derecho "Pedido actual" con filas visuales, detalle por línea (ID, Ref, nota, quitar),
  steppers (- qty +), dividir cuenta, cliente desplegable, descuento, propina +10%,
  métodos de pago configurados, adaptación a poca altura/ancho y CTA Cobrar de 60 px (F12)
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
from utils.ui_components import (
    RondaTooltip,
    aplicar_focus_ring,
    crear_dialogo,
    mejorar_scroll_frame,
)
from modules.cobro_modal import mostrar_modal_cobro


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
        self._badge_plus_activo = False
        self._badge_after_id = None
        self._toast_after_id = None
        self._toast_count = 0
        self._toast_last_pid = None
        self._cliente_expandido = False
        self._panel_ajuste_activo = None  # None | 'descuento' | 'propina'
        self._nota_proxima = ""
        self._procesando_cobro = False
        self._grid_cols = 3
        self._cat_max_visibles = 2
        self._modo_pedido_drawer = False
        self._drawer_abierto = False
        self._opciones_compactas = False
        self._opciones_expandidas = True
        self._pay_buttons = {}

        # Caché en memoria y pools de widgets reutilizables (cero destroy() al navegar categorías)
        self._cache_dirty = True
        self._cache_productos = []
        self._cache_populares = []
        self._cache_categorias = []
        self._card_pool = []
        self._card_by_pid = {}
        self._lbl_empty_cat = None
        self._cat_buttons = {}
        self._cat_layout_sig = None
        self._cart_row_pool = []
        self._cart_empty_box = None
        self._cart_empty_visible = False
        self._busca_after_id = None

        self.construir_tab()

    # ==========================================================
    # CONSTRUCCIÓN DE LA INTERFAZ (TOKENS.JSON + RESPONSIVA)
    # ==========================================================
    def construir_tab(self):
        self.tab.configure(fg_color=T.CANVAS_BG)

        # Barra resumen inferior (solo visible en anchos muy estrechos < 820 px lógicos)
        self.bar_resumen_movil = ctk.CTkFrame(
            self.tab, height=54, fg_color=T.COAL, corner_radius=0
        )
        self.lbl_resumen_movil = ctk.CTkLabel(
            self.bar_resumen_movil, text="0 uds · $0", font=T.font(13, "bold"),
            text_color=T.ON_COAL
        )
        self.lbl_resumen_movil.pack(side=tk.LEFT, padx=16, pady=12)
        self.btn_toggle_drawer = ctk.CTkButton(
            self.bar_resumen_movil, text="Ver pedido →", height=38, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT,
            font=T.font(12, "bold"), command=self._alternar_drawer_pedido
        )
        self.btn_toggle_drawer.pack(side=tk.RIGHT, padx=14, pady=8)

        # Contenedor principal horizontal (Catálogo + Pedido actual)
        self.main_split = ctk.CTkFrame(self.tab, fg_color="transparent", corner_radius=0)
        self.main_split.pack(fill=tk.BOTH, expand=True)

        # PANEL DERECHO: PEDIDO ACTUAL (364-410 px en escritorio, adaptable)
        self.frame_pos_right = ctk.CTkFrame(
            self.main_split, width=396, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL
        )
        self.frame_pos_right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 16), pady=16)
        self.frame_pos_right.pack_propagate(False)

        self._construir_panel_pedido()

        # PANEL CENTRAL: VENTA RÁPIDA (CATÁLOGO VISUAL)
        self.frame_pos_left = ctk.CTkFrame(self.main_split, fg_color="transparent", corner_radius=0)
        self.frame_pos_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(20, 16), pady=16)

        self._construir_panel_catalogo()
        self.actualizar_categorias_rapidas()

    def adaptar_viewport(self, avail_w, avail_h):
        """Adapta columnas de catálogo, píldoras de categoría, ancho de pedido y opciones según tamaño real."""
        # 1. ¿Modo drawer estrecho (< 820px de área útil)?
        necesita_drawer = avail_w < 820
        if necesita_drawer != self._modo_pedido_drawer:
            self._modo_pedido_drawer = necesita_drawer
            if necesita_drawer:
                self._drawer_abierto = False
                self.frame_pos_right.pack_forget()
                self.bar_resumen_movil.pack(side=tk.BOTTOM, fill=tk.X)
                if not self.frame_pos_left.winfo_ismapped():
                    self.frame_pos_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=14, pady=12)
            else:
                self.bar_resumen_movil.pack_forget()
                if not self.frame_pos_left.winfo_ismapped():
                    self.frame_pos_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(20, 16), pady=16)
                if not self.frame_pos_right.winfo_ismapped():
                    self.frame_pos_right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 16), pady=16)

        if not self._modo_pedido_drawer:
            target_right = 410 if avail_w >= 1180 else 364
            self.frame_pos_right.configure(width=target_right)
            cat_w = avail_w - target_right - 52
        else:
            cat_w = avail_w - 28

        # 2. Número de columnas del catálogo y píldoras de categorías visibles sin recorte
        nuevas_cols = 3 if cat_w >= 560 else 2
        nuevo_cat_max = 3 if cat_w >= 620 else 2
        if nuevo_cat_max != self._cat_max_visibles:
            self._cat_max_visibles = nuevo_cat_max
            self.actualizar_categorias_rapidas()

        if nuevas_cols != self._grid_cols:
            self._grid_cols = nuevas_cols
            for c in range(3):
                self.frame_botonera.columnconfigure(c, weight=1 if c < nuevas_cols else 0, uniform="prodcol" if c < nuevas_cols else "")
            if self.modo_vista == "botonera":
                self._cargar_botonera(self.entry_busca_pos.get())

        # 3. Altura reducida (<= 660px lógicos, ej. 1024x640 o 1366x768 al 125%-150%): agrupar opciones secundarias
        necesita_compacto_h = avail_h <= 660
        if necesita_compacto_h != self._opciones_compactas:
            self._opciones_compactas = necesita_compacto_h
            if necesita_compacto_h:
                self._opciones_expandidas = False
                self.btn_toggle_opciones.pack(fill=tk.X, pady=(0, 6), before=self.row_tot)
                self.secondary_options_wrap.pack_forget()
                self.btn_toggle_opciones.configure(text="Opciones de cobro y pago  ▾")
            else:
                self._opciones_expandidas = True
                self.btn_toggle_opciones.pack_forget()
                if not self.secondary_options_wrap.winfo_ismapped():
                    self.secondary_options_wrap.pack(fill=tk.X, before=self.row_tot)

        for sf in (getattr(self, "frame_botonera", None), getattr(self, "frame_carro_items", None)):
            if sf is not None and hasattr(sf, "_refrescar_scroll"):
                sf.after_idle(sf._refrescar_scroll)

    def _alternar_drawer_pedido(self):
        if not self._modo_pedido_drawer:
            return
        self._drawer_abierto = not self._drawer_abierto
        if self._drawer_abierto:
            self.frame_pos_left.pack_forget()
            self.frame_pos_right.pack(fill=tk.BOTH, expand=True, padx=14, pady=12)
            self.btn_toggle_drawer.configure(text="← Volver al catálogo")
        else:
            self.frame_pos_right.pack_forget()
            self.frame_pos_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=14, pady=12)
            self.btn_toggle_drawer.configure(text="Ver pedido →")

    def _alternar_opciones_secundarias(self):
        self._opciones_expandidas = not self._opciones_expandidas
        if self._opciones_expandidas:
            self.secondary_options_wrap.pack(fill=tk.X, before=self.row_tot)
            self.btn_toggle_opciones.configure(text="Ocultar opciones  ▴")
        else:
            self.secondary_options_wrap.pack_forget()
            self.btn_toggle_opciones.configure(text="Opciones de cobro y pago  ▾")
        if hasattr(self.frame_carro_items, "_refrescar_scroll"):
            self.frame_carro_items.after_idle(self.frame_carro_items._refrescar_scroll)

    def _construir_panel_catalogo(self):
        # 1. Encabezado: "Venta rápida" + estado real de red / sincronización
        hdr = ctk.CTkFrame(self.frame_pos_left, fg_color="transparent")
        hdr.pack(fill=tk.X, pady=(0, 12))

        ctk.CTkLabel(
            hdr, text="Venta rápida", font=T.font(24, "bold"),
            text_color=T.TEXT_PRIMARY, anchor="w"
        ).pack(side=tk.LEFT)

        self.app.lbl_conexion_pos = ctk.CTkLabel(
            hdr, text="● En línea", font=T.font(12, "bold"),
            text_color=T.SUCCESS_TEXT
        )
        self.app.lbl_conexion_pos.pack(side=tk.RIGHT, pady=(6, 0))
        self.app.verificar_conexion_async()

        self.lbl_estado_nube = ctk.CTkLabel(hdr, text="", font=T.font(10, "bold"), text_color=T.TEXT_MUTED)
        self.lbl_estado_nube.pack(side=tk.RIGHT, padx=(0, 12), pady=(6, 0))
        self.actualizar_estado_nube()

        # 2. Barra de búsqueda estilo píldora con borde edge, lupa, lector/tabla y F2
        self.search_bar = ctk.CTkFrame(
            self.frame_pos_left, height=T.HEIGHT_TOUCH, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=14
        )
        self.search_bar.pack(fill=tk.X, pady=(0, 12))
        self.search_bar.pack_propagate(False)

        ico_search = cargar_icono_ctk("search", "muted", (18, 18))
        if ico_search:
            ctk.CTkLabel(self.search_bar, text="", image=ico_search).pack(side=tk.LEFT, padx=(14, 6))

        self.entry_busca_pos = ctk.CTkEntry(
            self.search_bar, font=T.font(12),
            fg_color="transparent", border_width=0,
            text_color=T.TEXT_PRIMARY,
            placeholder_text="Buscar producto o escanear código",
            placeholder_text_color=T.TEXT_MUTED,
        )
        self.entry_busca_pos.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(2, 6), pady=4)
        self.entry_busca_pos.bind("<KeyRelease>", self._on_busca_keyrelease)
        self.entry_busca_pos.bind("<Return>", self.pos_on_busca_enter)
        self.entry_busca_pos.bind("<FocusIn>", lambda _e: self.search_bar.configure(border_color=T.FOCUS_RING, border_width=2), add="+")
        self.entry_busca_pos.bind("<FocusOut>", lambda _e: self.search_bar.configure(border_color=T.BORDER_SUBTLE, border_width=1), add="+")

        btn_f2 = ctk.CTkButton(
            self.search_bar, text="F2", width=38, height=32, corner_radius=8,
            fg_color=T.BADGE_KEY_BG, hover_color=T.NEUTRAL_HOVER,
            text_color=T.BADGE_KEY_TEXT, font=T.font(11, "bold"),
            command=self._enfocar_buscador
        )
        btn_f2.pack(side=tk.RIGHT, padx=(4, 10), pady=8)
        RondaTooltip(btn_f2, "Atajo F2: enfocar buscador o lector de códigos")

        ico_barcode = cargar_icono_ctk("barcode", "auto", (18, 18))
        btn_bc = ctk.CTkButton(
            self.search_bar, text="" if ico_barcode else "||||", image=ico_barcode,
            width=38, height=32, corner_radius=8,
            fg_color=T.BADGE_KEY_BG, hover_color=T.NEUTRAL_HOVER,
            text_color=T.TEXT_PRIMARY, command=self._enfocar_buscador
        )
        btn_bc.pack(side=tk.RIGHT, padx=2, pady=8)
        RondaTooltip(btn_bc, "Escanear código de barras (Enter agrega al pedido)")

        # 3. Barra de categorías en píldoras
        self.frame_cats = ctk.CTkFrame(self.frame_pos_left, fg_color="transparent")
        self.frame_cats.pack(fill=tk.X, pady=(0, 10))

        # 4. Contenedor principal del catálogo (Tarjetas / Tabla)
        self.frame_catalogo_wrap = ctk.CTkFrame(self.frame_pos_left, fg_color="transparent")
        self.frame_catalogo_wrap.pack(fill=tk.BOTH, expand=True)

        # -- VISTA 1: TARJETAS VISUALES (3 o 2 COLUMNAS)
        self.frame_botonera = ctk.CTkScrollableFrame(
            self.frame_catalogo_wrap, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=T.BORDER_SUBTLE,
            scrollbar_button_hover_color=T.BORDER_STRONG,
        )
        mejorar_scroll_frame(self.frame_botonera, ancho=8)
        for c in range(3):
            self.frame_botonera.columnconfigure(c, weight=1, uniform="prodcol")

        # -- VISTA 2: TABLA CLÁSICA (acceso directo desde menú ••• o barra superior de tabla)
        self.frame_vista_tabla = ctk.CTkFrame(
            self.frame_catalogo_wrap, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL
        )

        bar_tabla = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        bar_tabla.pack(fill=tk.X, padx=14, pady=(12, 6))
        ctk.CTkLabel(
            bar_tabla, text="Vista tabla (ID, referencia, precio y nota personalizada)",
            font=T.font(11, "bold"), text_color=T.TEXT_SECONDARY
        ).pack(side=tk.LEFT)
        self.btn_toggle_vista = ctk.CTkButton(
            bar_tabla, text="← Volver a tarjetas", width=138, height=34, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
            border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"),
            command=self.alternar_vista
        )
        self.btn_toggle_vista.pack(side=tk.RIGHT)

        tbl_wrap = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        tbl_wrap.pack(fill=tk.BOTH, expand=True, padx=14, pady=4)

        columnas_prod = ("id", "codigo", "nombre", "precio", "stock")
        self.tabla_pos_prod = ttk.Treeview(tbl_wrap, columns=columnas_prod, show="headings")
        headers_prod = [("ID", 40), ("Ref", 92), ("Nombre", 190), ("Precio", 90), ("Stock", 64)]
        for col, (texto, ancho) in zip(columnas_prod, headers_prod):
            self.tabla_pos_prod.heading(col, text=texto)
            anc = tk.E if col in ("precio", "stock") else (tk.W if col == "nombre" else tk.CENTER)
            self.tabla_pos_prod.column(col, width=ancho, minwidth=36, anchor=anc)
        sb_ty = ttk.Scrollbar(tbl_wrap, orient=tk.VERTICAL, command=self.tabla_pos_prod.yview)
        sb_tx = ttk.Scrollbar(tbl_wrap, orient=tk.HORIZONTAL, command=self.tabla_pos_prod.xview)
        self.tabla_pos_prod.configure(yscrollcommand=sb_ty.set, xscrollcommand=sb_tx.set)
        sb_tx.pack(side=tk.BOTTOM, fill=tk.X)
        self.tabla_pos_prod.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_ty.pack(side=tk.RIGHT, fill=tk.Y)
        self.tabla_pos_prod.bind("<<TreeviewSelect>>", self.pos_on_producto_select)
        self.tabla_pos_prod.bind("<Double-1>", lambda e: self.pos_agregar_al_carrito())

        frame_control_add = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        frame_control_add.pack(fill=tk.X, padx=14, pady=(6, 4))

        ctk.CTkLabel(frame_control_add, text="Cant:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=0, column=0, padx=2, sticky=tk.W)
        self.entry_cant_pos = ctk.CTkEntry(frame_control_add, font=T.font(11, "bold"), width=58, height=34, justify=tk.CENTER, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        self.entry_cant_pos.grid(row=0, column=1, padx=4, pady=2)
        self.entry_cant_pos.insert(0, "1")
        self.entry_cant_pos.bind("<Return>", self.pos_on_cant_enter)
        aplicar_focus_ring(self.entry_cant_pos)

        ctk.CTkLabel(frame_control_add, text="Precio ($):", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=0, column=2, padx=2, sticky=tk.W)
        self.entry_precio_pos = ctk.CTkEntry(frame_control_add, font=T.font(11, "bold"), width=92, height=34, justify=tk.RIGHT, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        self.entry_precio_pos.grid(row=0, column=3, padx=4, pady=2)
        self.entry_precio_pos.bind("<Return>", self.pos_on_precio_enter)
        aplicar_focus_ring(self.entry_precio_pos)

        ctk.CTkLabel(frame_control_add, text="Nota:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).grid(row=1, column=0, padx=2, sticky=tk.W)
        self.entry_nota_pos = ctk.CTkEntry(frame_control_add, font=T.font(10), height=34, placeholder_text="Ej: bien fría, sin hielo...", fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        self.entry_nota_pos.grid(row=1, column=1, columnspan=3, sticky=tk.EW, padx=4, pady=2)
        self.entry_nota_pos.bind("<Return>", self.pos_on_precio_enter)
        aplicar_focus_ring(self.entry_nota_pos)

        ctk.CTkButton(
            frame_control_add, text="+ Agregar", font=T.font(11, "bold"),
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT,
            height=40, corner_radius=T.RADIUS_CONTROL,
            command=self.pos_agregar_al_carrito
        ).grid(row=0, column=4, rowspan=2, padx=8, sticky=tk.NS)

        frame_pos_preview = ctk.CTkFrame(self.frame_vista_tabla, fg_color="transparent")
        frame_pos_preview.pack(fill=tk.X, padx=14, pady=(4, 12))
        frame_pos_img_container = ctk.CTkFrame(
            frame_pos_preview, fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_SUBTLE,
            border_width=1, width=160, height=78, corner_radius=8
        )
        frame_pos_img_container.pack(side=tk.LEFT)
        frame_pos_img_container.pack_propagate(False)
        self.lbl_pos_foto_preview = tk.Label(
            frame_pos_img_container, text="Sin foto", font=T.font(9, "italic"),
            bg=T.resolve(T.SURFACE_SUBTLE), fg=T.resolve(T.TEXT_MUTED), compound="center"
        )
        self.lbl_pos_foto_preview.pack(expand=True, fill=tk.BOTH)

        self.frame_botonera.pack(fill=tk.BOTH, expand=True)

        # Toast flotante agrupado ("✓ Producto agregado") ubicado en la cabecera para nunca tapar tarjetas
        self.toast_frame = ctk.CTkFrame(
            self.frame_pos_left, height=34, corner_radius=17,
            fg_color=T.TOAST_BG, border_color=T.TOAST_BORDER, border_width=1
        )
        ico_check = cargar_icono_ctk("check_green", "solid", (15, 15))
        if ico_check:
            ctk.CTkLabel(self.toast_frame, text="", image=ico_check).pack(side=tk.LEFT, padx=(12, 5), pady=6)
        self.lbl_toast = ctk.CTkLabel(
            self.toast_frame, text="Producto agregado", font=T.font(11, "bold"),
            text_color=T.ON_COAL
        )
        self.lbl_toast.pack(side=tk.LEFT, padx=(2, 14), pady=6)

    def _construir_panel_pedido(self):
        # 1. Encabezado "Pedido actual" + menú •••
        hdr_carro = ctk.CTkFrame(self.frame_pos_right, fg_color="transparent")
        hdr_carro.pack(fill=tk.X, padx=16, pady=(12, 6))

        ctk.CTkLabel(
            hdr_carro, text="Pedido actual", font=T.font(17, "bold"),
            text_color=T.TEXT_PRIMARY, anchor="w"
        ).pack(side=tk.LEFT)

        self.btn_menu_pedido = ctk.CTkButton(
            hdr_carro, text="•••", width=34, height=30, corner_radius=T.RADIUS_CONTROL,
            fg_color="transparent", hover_color=T.SURFACE_SUBTLE,
            text_color=T.TEXT_PRIMARY, font=T.font(13, "bold"),
            command=self._abrir_menu_pedido
        )
        self.btn_menu_pedido.pack(side=tk.RIGHT)
        RondaTooltip(self.btn_menu_pedido, "Más opciones: Vista tabla, Cortesía, Vaciar pedido")

        # 2. Selector de servicio: [ Mostrador ]  [ Enviar a mesa ]
        row_serv = ctk.CTkFrame(self.frame_pos_right, fg_color="transparent")
        row_serv.pack(fill=tk.X, padx=16, pady=(0, 6))
        row_serv.columnconfigure(0, weight=1)
        row_serv.columnconfigure(1, weight=1)

        ico_store = cargar_icono_ctk("store", "auto", (15, 15))
        ctk.CTkButton(
            row_serv, text=" Mostrador", image=ico_store, compound="left",
            height=36, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_SUBTLE, hover_color=T.NEUTRAL_HOVER,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"),
            border_width=0, command=self._enfocar_buscador
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

        ico_table = cargar_icono_ctk("table", "auto", (15, 15))
        ctk.CTkButton(
            row_serv, text=" Enviar a mesa", image=ico_table, compound="left",
            height=36, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_STRONG, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"),
            command=self.enviar_carrito_a_mesa
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # 3. Pie fijo inferior (Total + Cobrar 60 px SIEMPRE visibles; opciones colapsables en poca altura)
        self.footer_wrap = ctk.CTkFrame(self.frame_pos_right, fg_color="transparent")
        self.footer_wrap.pack(side=tk.BOTTOM, fill=tk.X, padx=16, pady=(4, 12))

        ctk.CTkFrame(self.footer_wrap, height=1, fg_color=T.BORDER_SUBTLE, corner_radius=0).pack(fill=tk.X, pady=(0, 8))

        # Botón colapsable de opciones (solo se muestra cuando altura <= 660px)
        self.btn_toggle_opciones = ctk.CTkButton(
            self.footer_wrap, text="Opciones de cobro y pago  ▾", height=32, corner_radius=8,
            fg_color=T.SURFACE_SUBTLE, hover_color=T.NEUTRAL_HOVER,
            border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"),
            command=self._alternar_opciones_secundarias
        )

        # Contenedor de opciones secundarias (visible en altura normal, colapsable en pantallas bajas)
        self.secondary_options_wrap = ctk.CTkFrame(self.footer_wrap, fg_color="transparent")
        self.secondary_options_wrap.pack(fill=tk.X)

        # -- 3a. Fila Añadir nota | Dividir cuenta (botones limpios con contorno uniforme)
        row_actions = ctk.CTkFrame(self.secondary_options_wrap, fg_color="transparent")
        row_actions.pack(fill=tk.X, pady=(0, 6))
        row_actions.columnconfigure(0, weight=1, uniform="rowact")
        row_actions.columnconfigure(1, weight=1, uniform="rowact")

        ico_note = cargar_icono_ctk("note", "auto", (14, 14))
        ctk.CTkButton(
            row_actions, text=" Añadir nota", image=ico_note, compound="left",
            width=10, height=32, corner_radius=8,
            fg_color=T.SURFACE_SUBTLE, hover_color=T.NEUTRAL_HOVER,
            border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"),
            command=self._abrir_dialogo_nota
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

        ico_split = cargar_icono_ctk("split", "auto", (14, 14))
        ctk.CTkButton(
            row_actions, text=" Dividir cuenta", image=ico_split, compound="left",
            width=10, height=32, corner_radius=8,
            fg_color=T.SURFACE_SUBTLE, hover_color=T.NEUTRAL_HOVER,
            border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"),
            command=self.pos_dividir_cuenta
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # -- 3b. Tarjeta desplegable "Agregar cliente ▾" (padding interior de 3px para no pisar el borde)
        self.cliente_card = ctk.CTkFrame(
            self.secondary_options_wrap, height=36, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_CONTROL
        )
        self.cliente_card.pack(fill=tk.X, pady=(0, 6))
        self.cliente_card.pack_propagate(False)

        self.lbl_cliente_chevron = ctk.CTkLabel(
            self.cliente_card, text="▾", font=T.font(11, "bold"),
            text_color=T.TEXT_MUTED, width=22
        )
        self.lbl_cliente_chevron.pack(side=tk.RIGHT, padx=(0, 8), pady=3)
        self.lbl_cliente_chevron.bind("<Button-1>", lambda _e: self._alternar_panel_cliente())

        ico_user = cargar_icono_ctk("user", "auto", (14, 14))
        self.btn_toggle_cliente = ctk.CTkButton(
            self.cliente_card, text="  Agregar cliente", image=ico_user, compound="left",
            anchor="w", height=28, corner_radius=8,
            fg_color="transparent", hover_color=T.SURFACE_SUBTLE,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"),
            command=self._alternar_panel_cliente
        )
        self.btn_toggle_cliente.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(4, 2), pady=3)

        self.frame_cliente_body = ctk.CTkFrame(
            self.secondary_options_wrap, fg_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_CONTROL
        )
        cli_grid = ctk.CTkFrame(self.frame_cliente_body, fg_color="transparent")
        cli_grid.pack(fill=tk.X, padx=8, pady=6)
        cli_grid.columnconfigure(0, weight=1)
        cli_grid.columnconfigure(1, weight=1)

        c1 = ctk.CTkFrame(cli_grid, fg_color="transparent")
        c1.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        ctk.CTkLabel(c1, text="Nombre", font=T.font(9, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W)
        self.app.entry_cliente_nombre = ctk.CTkEntry(
            c1, font=T.font(10), height=30, corner_radius=6,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY
        )
        self.app.entry_cliente_nombre.pack(fill=tk.X)
        self.app.entry_cliente_nombre.bind("<KeyRelease>", lambda _e: self._refrescar_label_cliente())
        aplicar_focus_ring(self.app.entry_cliente_nombre)

        c2 = ctk.CTkFrame(cli_grid, fg_color="transparent")
        c2.grid(row=0, column=1, padx=(4, 0), sticky="ew")
        pais = self.app.config.get("pais_operacion", "Colombia") if self.app.config else "Colombia"
        self.app.lbl_cliente_identificacion = ctk.CTkLabel(
            c2, text=obtener_label_id_fiscal(pais), font=T.font(9, "bold"), text_color=T.TEXT_MUTED
        )
        self.app.lbl_cliente_identificacion.pack(anchor=tk.W)
        self.app.entry_cliente_identificacion = ctk.CTkEntry(
            c2, font=T.font(10), height=30, corner_radius=6,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY
        )
        self.app.entry_cliente_identificacion.pack(fill=tk.X)
        self.app.entry_cliente_identificacion.bind("<Return>", self.pos_buscar_cliente_por_id)
        self.app.entry_cliente_identificacion.bind("<FocusOut>", self.pos_buscar_cliente_por_id)
        aplicar_focus_ring(self.app.entry_cliente_identificacion)

        # -- 3c. Botones [ Descuento ] y [ Propina ] + editor inline compacto
        self.row_adj = ctk.CTkFrame(self.secondary_options_wrap, fg_color="transparent")
        self.row_adj.pack(fill=tk.X, pady=(0, 4))
        self.row_adj.columnconfigure(0, weight=1)
        self.row_adj.columnconfigure(1, weight=1)

        ico_tag = cargar_icono_ctk("tag", "auto", (14, 14))
        self.btn_descuento = ctk.CTkButton(
            self.row_adj, text=" Descuento", image=ico_tag, compound="left",
            height=34, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"),
            command=lambda: self._alternar_ajuste("descuento")
        )
        self.btn_descuento.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        ico_tip = cargar_icono_ctk("tip", "auto", (14, 14))
        self.btn_propina = ctk.CTkButton(
            self.row_adj, text=" Propina", image=ico_tip, compound="left",
            height=34, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"),
            command=lambda: self._alternar_ajuste("propina")
        )
        self.btn_propina.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        self.frame_ajuste_inline = ctk.CTkFrame(
            self.secondary_options_wrap, fg_color=T.SURFACE_SUBTLE,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_CONTROL
        )
        self.lbl_ajuste_titulo = ctk.CTkLabel(
            self.frame_ajuste_inline, text="Descuento ($):", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY
        )
        self.lbl_ajuste_titulo.pack(side=tk.LEFT, padx=(10, 4), pady=6)

        self.entry_descuento = ctk.CTkEntry(
            self.frame_ajuste_inline, width=90, height=30, corner_radius=6,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            font=T.font(11, "bold")
        )
        self.entry_descuento.insert(0, "0")
        self.entry_descuento.bind("<KeyRelease>", lambda _e: self.pos_actualizar_tabla_carrito())
        aplicar_focus_ring(self.entry_descuento)

        self.entry_propina = ctk.CTkEntry(
            self.frame_ajuste_inline, width=90, height=30, corner_radius=6,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            font=T.font(11, "bold")
        )
        self.entry_propina.insert(0, "0")
        self.entry_propina.bind("<KeyRelease>", lambda _e: self.pos_actualizar_tabla_carrito())
        aplicar_focus_ring(self.entry_propina)

        self.btn_propina_10 = ctk.CTkButton(
            self.frame_ajuste_inline, text="+10%", width=48, height=30, corner_radius=7,
            fg_color=T.ACCENT_SOFT_BG, hover_color=T.ACCENT_SOFT_HOVER,
            border_color=T.ACCENT_SOFT_BORDER, border_width=1,
            text_color=T.ACCENT_SOFT_TEXT, font=T.font(10, "bold"),
            command=self.aplicar_propina_10
        )
        self.btn_ajuste_cero = ctk.CTkButton(
            self.frame_ajuste_inline, text="Quitar", width=54, height=30, corner_radius=7,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
            text_color=T.TEXT_MUTED, font=T.font(10, "bold"),
            command=self._limpiar_ajuste_activo
        )

        # -- 3d. Sección "Método de pago" (3 tarjetas principales + chips Colombia)
        ctk.CTkLabel(
            self.secondary_options_wrap, text="Método de pago", font=T.font(11, "bold"),
            text_color=T.TEXT_PRIMARY, anchor="w"
        ).pack(fill=tk.X, pady=(2, 4))

        pay_main = ctk.CTkFrame(self.secondary_options_wrap, fg_color="transparent")
        pay_main.pack(fill=tk.X, pady=(0, 4))
        for c in range(3):
            pay_main.columnconfigure(c, weight=1, uniform="paymain")

        principales = [
            ("Efectivo", "Efectivo", "cash", "Pago en efectivo"),
            ("Datáfono", "Tarjeta", "card", "Datáfono / Tarjeta débito o crédito"),
            ("Transferencia", "Transf.", "transfer", "Transferencia bancaria"),
        ]
        for idx, (clave, titulo, ico_nom, tip) in enumerate(principales):
            ico = cargar_icono_ctk(ico_nom, "auto", (14, 14))
            btn = ctk.CTkButton(
                pay_main, text=f" {titulo}", image=ico, compound="left",
                height=36, corner_radius=T.RADIUS_CONTROL,
                font=T.font(10, "bold"),
                command=lambda k=clave: self._seleccionar_metodo_pago(k)
            )
            btn.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 3, 0 if idx == 2 else 3))
            RondaTooltip(btn, tip)
            self._pay_buttons[clave] = btn

        pay_extra = ctk.CTkFrame(self.secondary_options_wrap, fg_color="transparent")
        pay_extra.pack(fill=tk.X, pady=(0, 6))
        for c in range(4):
            pay_extra.columnconfigure(c, weight=1, uniform="payextra")

        for idx, clave in enumerate(("Nequi", "Daviplata", "Mixto", "Fiado")):
            btn = ctk.CTkButton(
                pay_extra, text=clave, height=26, corner_radius=8,
                font=T.font(10, "bold"),
                command=lambda k=clave: self._seleccionar_metodo_pago(k)
            )
            btn.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 2, 0 if idx == 3 else 2))
            self._pay_buttons[clave] = btn

        self._refrescar_botones_pago()

        # -- 3e. Fila Total grande + Botón dorado Cobrar → [F12] de 60 px (SIEMPRE visible)
        self.row_tot = ctk.CTkFrame(self.footer_wrap, fg_color="transparent")
        self.row_tot.pack(fill=tk.X, pady=(2, 8))

        ctk.CTkLabel(
            self.row_tot, text="Total", font=T.font(15, "bold"),
            text_color=T.TEXT_PRIMARY
        ).pack(side=tk.LEFT, anchor="s", pady=(0, 4))

        self.lbl_total_pos = ctk.CTkLabel(
            self.row_tot, text="$0", font=T.font(26, "bold"),
            text_color=T.TEXT_PRIMARY
        )
        self.lbl_total_pos.pack(side=tk.RIGHT)

        # CTA Principal Dorado de 60 px (tokens.json height.checkout = 60) con insignia F12
        self.btn_cobrar_card = ctk.CTkFrame(
            self.footer_wrap, height=T.HEIGHT_CHECKOUT, corner_radius=14,
            fg_color=T.PRIMARY_BG, border_color=T.AMBER, border_width=1
        )
        self.btn_cobrar_card.pack(fill=tk.X)
        self.btn_cobrar_card.pack_propagate(False)

        self.badge_f12 = ctk.CTkFrame(
            self.btn_cobrar_card, width=46, height=30, corner_radius=8,
            fg_color=T.AMBER
        )
        self.badge_f12.place(relx=0.96, rely=0.5, anchor="e")
        self.badge_f12.pack_propagate(False)
        self.lbl_f12 = ctk.CTkLabel(
            self.badge_f12, text="F12", font=T.font(11, "bold"),
            text_color=T.ON_GOLD
        )
        self.lbl_f12.pack(expand=True)

        self.lbl_cobrar = ctk.CTkLabel(
            self.btn_cobrar_card, text="Cobrar  →", font=T.font(16, "bold"),
            text_color=T.ON_GOLD
        )
        self.lbl_cobrar.place(relx=0.47, rely=0.5, anchor="center")

        def _hover_in(_e):
            if not self._procesando_cobro:
                self.btn_cobrar_card.configure(fg_color=T.PRIMARY_HOVER)

        def _hover_out(_e):
            if not self._procesando_cobro:
                self.btn_cobrar_card.configure(fg_color=T.PRIMARY_BG)

        for w in (self.btn_cobrar_card, self.lbl_cobrar, self.badge_f12, self.lbl_f12):
            w.bind("<Button-1>", lambda _e: self.pos_procesar_venta())
            w.bind("<Enter>", _hover_in)
            w.bind("<Leave>", _hover_out)

        # 4. Lista moderna scrolleable de ítems del pedido (auto-oculta barra cuando no hay overflow)
        self.frame_carro_items = ctk.CTkScrollableFrame(
            self.frame_pos_right, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=T.BORDER_SUBTLE,
            scrollbar_button_hover_color=T.BORDER_STRONG,
        )
        mejorar_scroll_frame(self.frame_carro_items, ancho=7)
        self.frame_carro_items.pack(fill=tk.BOTH, expand=True, padx=10, pady=(2, 0))
        self.pos_actualizar_tabla_carrito()

    # ==========================================================
    # CONTROLES AUXILIARES DEL PANEL DERECHO
    # ==========================================================
    def _enfocar_buscador(self):
        self.entry_busca_pos.focus_set()
        self.entry_busca_pos.select_range(0, tk.END)

    def _abrir_menu_pedido(self):
        menu = tk.Menu(
            self.frame_pos_right, tearoff=0,
            bg=T.resolve(T.SURFACE_BG), fg=T.resolve(T.TEXT_PRIMARY),
            activebackground=T.resolve(T.SELECTED_BG), activeforeground=T.resolve(T.TEXT_PRIMARY),
        )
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
            # Acordeón exclusivo: cerrar editor inline de descuento/propina para no aplastar el carrito
            if self._panel_ajuste_activo is not None:
                self._panel_ajuste_activo = None
                self.frame_ajuste_inline.pack_forget()
            self.frame_cliente_body.pack(fill=tk.X, pady=(0, 6), after=self.cliente_card)
            self.lbl_cliente_chevron.configure(text="▴")
            self.app.entry_cliente_nombre.focus_set()
        else:
            self.frame_cliente_body.pack_forget()
            self.lbl_cliente_chevron.configure(text="▾")
        if hasattr(self.frame_carro_items, "_refrescar_scroll"):
            self.frame_carro_items.after_idle(self.frame_carro_items._refrescar_scroll)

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
            if hasattr(self.frame_carro_items, "_refrescar_scroll"):
                self.frame_carro_items.after_idle(self.frame_carro_items._refrescar_scroll)
            return

        # Acordeón exclusivo: colapsar formulario de cliente para mantener visibilidad del carrito
        if self._cliente_expandido:
            self._cliente_expandido = False
            self.frame_cliente_body.pack_forget()
            self.lbl_cliente_chevron.configure(text="▾")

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
        if hasattr(self.frame_carro_items, "_refrescar_scroll"):
            self.frame_carro_items.after_idle(self.frame_carro_items._refrescar_scroll)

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

    def _abrir_detalle_linea(self, idx):
        """Abre detalle completo de una línea del pedido: nombre completo, ID/Ref, cantidad, nota y quitar."""
        if not (0 <= idx < len(self.app.carrito)):
            return
        item = self.app.carrito[idx]
        win = crear_dialogo(self.app.root, "Detalle de línea del pedido", 420, 320, focus_restore=self.entry_busca_pos)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill=tk.BOTH, expand=True, padx=22, pady=18)

        ctk.CTkLabel(
            body, text=item["nombre"], font=T.font(14, "bold"),
            text_color=T.TEXT_PRIMARY, wraplength=370, justify=tk.LEFT, anchor="w"
        ).pack(fill=tk.X)

        ref_txt = item.get("codigo") or "---"
        ctk.CTkLabel(
            body,
            text=f"ID #{item['id']}  ·  Ref: {ref_txt}  ·  Unitario: {T.fmt_cop(item['precio'])}",
            font=T.font(10, "bold"), text_color=T.TEXT_MUTED, anchor="w"
        ).pack(fill=tk.X, pady=(2, 12))

        ctk.CTkLabel(body, text="Cantidad:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor="w")
        ent_cant = ctk.CTkEntry(body, height=36, font=T.font(12, "bold"), fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        ent_cant.pack(fill=tk.X, pady=(2, 10))
        ent_cant.insert(0, str(item["cantidad"]))
        aplicar_focus_ring(ent_cant)

        ctk.CTkLabel(body, text="Nota de preparación / barra:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor="w")
        ent_nota = ctk.CTkEntry(body, height=36, font=T.font(11), placeholder_text="Ej: bien fría, sin hielo, limón aparte...", fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        ent_nota.pack(fill=tk.X, pady=(2, 16))
        if item.get("nota"):
            ent_nota.insert(0, item["nota"])
        aplicar_focus_ring(ent_nota)
        ent_nota.focus_set()

        def guardar():
            try:
                nueva_c = int(ent_cant.get().strip())
            except ValueError:
                messagebox.showerror("Error", "Ingresa una cantidad entera válida.", parent=win)
                return
            if nueva_c <= 0:
                self.app.carrito.pop(idx)
            else:
                disp = database.obtener_stock_disponible_producto(item["id"])
                en_otros = sum(x["cantidad"] for j, x in enumerate(self.app.carrito) if x["id"] == item["id"] and j != idx)
                if en_otros + nueva_c > disp:
                    messagebox.showwarning("Sin stock", f"Stock máximo disponible: {disp}", parent=win)
                    return
                item["cantidad"] = nueva_c
                item["nota"] = ent_nota.get().strip()
            win._cerrar_seguro()
            self.pos_actualizar_tabla_carrito()

        def quitar():
            if 0 <= idx < len(self.app.carrito):
                self.app.carrito.pop(idx)
            win._cerrar_seguro()
            self.pos_actualizar_tabla_carrito()

        row_b = ctk.CTkFrame(body, fg_color="transparent")
        row_b.pack(fill=tk.X)
        ctk.CTkButton(
            row_b, text="Quitar línea", height=40, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER,
            border_color=T.DANGER_SOFT_BORDER, border_width=1,
            text_color=T.DANGER_TEXT, font=T.font(11, "bold"), command=quitar
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ctk.CTkButton(
            row_b, text="Guardar cambios", height=40, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER,
            text_color=T.PRIMARY_TEXT, font=T.font(11, "bold"), command=guardar
        ).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(6, 0))

    def _abrir_dialogo_nota(self):
        if self.app.carrito:
            self._abrir_detalle_linea(len(self.app.carrito) - 1)
        else:
            nota = simpledialog.askstring(
                "Nota rápida",
                "Escribe una nota para el próximo producto que agregues:",
                initialvalue=self._nota_proxima,
                parent=self.tab,
            )
            if nota is not None:
                self._nota_proxima = nota.strip()

    def _mostrar_toast(self, pid=None, texto_base="Producto agregado"):
        """Muestra aviso breve en la cabecera (sin tapar tarjetas ni robar foco al lector)."""
        try:
            if self._toast_after_id:
                self.app.root.after_cancel(self._toast_after_id)
                self._toast_after_id = None
            if pid is not None and pid == self._toast_last_pid and self._toast_count > 0:
                self._toast_count += 1
            else:
                self._toast_last_pid = pid
                self._toast_count = 1
            txt = f"{texto_base} (×{self._toast_count})" if self._toast_count > 1 else texto_base
            self.lbl_toast.configure(text=txt)
            self.toast_frame.place(relx=1.0, rely=0.0, x=0, y=0, anchor="ne")
            self.toast_frame.lift()
            self._toast_after_id = self.app.root.after(1800, self._ocultar_toast)
        except Exception:
            pass

    def _ocultar_toast(self):
        self._toast_after_id = None
        self._toast_count = 0
        self._toast_last_pid = None
        try:
            self.toast_frame.place_forget()
        except Exception:
            pass

    def _programar_fin_resaltado_plus(self):
        try:
            if self._badge_after_id:
                self.app.root.after_cancel(self._badge_after_id)
            self._badge_plus_activo = True
            self._badge_after_id = self.app.root.after(2200, self._apagar_resaltado_plus)
        except Exception:
            pass

    def _apagar_resaltado_plus(self):
        self._badge_after_id = None
        self._badge_plus_activo = False
        try:
            self.pos_actualizar_tabla_carrito()
        except Exception:
            pass

    # ==========================================================
    # CACHÉ EN MEMORIA, TEMA Y BÚSQUEDA CON DEBOUNCE
    # ==========================================================
    def invalidar_cache_catalogo(self):
        """Marca el catálogo en RAM como desactualizado para releer de SQLite en el próximo acceso."""
        self._cache_dirty = True

    def _asegurar_cache_catalogo(self):
        if not self._cache_dirty and self._cache_productos is not None:
            return
        prods_db = database.obtener_productos("")
        norm_all = []
        stock_by_id = {}
        for p in prods_db:
            pid = p[0]
            es_combo = int(p[10]) if len(p) > 10 and p[10] is not None else 0
            stock_real = database.obtener_stock_disponible_producto(pid) if es_combo else int(p[6] or 0)
            stock_by_id[pid] = stock_real
            norm_all.append((
                pid,
                p[1] or "",
                p[2] or "",
                p[3] or "",
                float(p[5] or 0.0),
                stock_real,
                int(p[7] if p[7] is not None else 5),
                p[9] or "",
                es_combo,
                p[11] if len(p) > 11 and p[11] else "",
            ))
        self._cache_productos = norm_all

        pop_db = database.obtener_productos_rapidos(limite=24)
        norm_pop = []
        for p in pop_db:
            pid = p[0]
            es_combo = int(p[6] or 0)
            stock_real = stock_by_id.get(pid, database.obtener_stock_disponible_producto(pid) if es_combo else int(p[5] or 0))
            norm_pop.append((
                pid,
                p[1] or "",
                p[2] or "",
                p[3] or "",
                float(p[4] or 0.0),
                stock_real,
                int(p[10]) if len(p) > 10 and p[10] is not None else 5,
                p[9] if len(p) > 9 and p[9] else "",
                es_combo,
                p[8] if len(p) > 8 and p[8] else "",
            ))
        self._cache_populares = norm_pop
        self._cache_categorias = [c[1] for c in database.obtener_categorias()]
        self._cache_dirty = False

    def _on_busca_keyrelease(self, _event=None):
        """Debounce de 85 ms en búsqueda para evitar redibujados intermedios al teclear rápido."""
        if self._busca_after_id is not None:
            try:
                self.app.root.after_cancel(self._busca_after_id)
            except Exception:
                pass
        self._busca_after_id = self.app.root.after(
            85, lambda: self._ejecutar_busqueda_debounced()
        )

    def _ejecutar_busqueda_debounced(self):
        self._busca_after_id = None
        self.pos_actualizar_lista_productos(self.entry_busca_pos.get())

    def refrescar_tema(self):
        """Actualiza colores de widgets nativos (tk.Frame/tk.Label) en pools de tarjetas, carrito y vista tabla."""
        try:
            self.lbl_pos_foto_preview.configure(
                bg=T.resolve(T.SURFACE_SUBTLE),
                fg=T.resolve(T.TEXT_MUTED),
            )
        except Exception:
            pass

        # Re-estilizar chips de categoría (estrella dorada vs texto en oscuro)
        self._refrescar_estilos_categorias()

        # Re-estilizar tarjetas del catálogo actualmente en pool (forzando firma)
        for slot in self._card_pool:
            slot["sig"] = None
            if slot.get("visible") and slot.get("item_data") is not None:
                self._pintar_slot_tarjeta(slot, slot["item_data"], slot["grid_pos"][0], slot["grid_pos"][1])

        # Re-estilizar filas del carrito actualmente en pool
        surf_hex = T.resolve(T.SURFACE_BG)
        border_hex = T.resolve(T.BORDER_SUBTLE)
        if self._cart_empty_box is not None:
            try:
                self._cart_empty_box.configure(bg=surf_hex)
                self._cart_empty_lbl.configure(bg=surf_hex, fg=T.resolve(T.TEXT_MUTED))
            except Exception:
                pass
        for slot in self._cart_row_pool:
            slot["sig"] = None
            try:
                slot["container"].configure(bg=surf_hex)
                slot["sep"].configure(bg=border_hex)
            except Exception:
                pass
        self.pos_actualizar_tabla_carrito()

    # ==========================================================
    # CATEGORÍAS Y CATÁLOGO VISUAL (POOLED · CERO DESTROY)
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

    def actualizar_categorias_rapidas(self, forzar=False):
        if forzar:
            self._cache_dirty = True
        self._asegurar_cache_catalogo()
        db_cats = self._cache_categorias
        max_db = max(1, int(getattr(self, "_cat_max_visibles", 2)))
        visibles = ["Populares", "Todas"] + db_cats[:max_db]
        ocultas = db_cats[max_db:]

        if self.categoria_activa not in visibles and self.categoria_activa in ocultas:
            visibles = ["Populares", "Todas"] + db_cats[:max(0, max_db - 1)] + [self.categoria_activa]
            ocultas = [c for c in db_cats if c not in visibles]

        layout_sig = (tuple(visibles), tuple(ocultas), max_db)
        if layout_sig == self._cat_layout_sig and self._cat_buttons and not forzar:
            self._refrescar_estilos_categorias()
            return

        self._cat_layout_sig = layout_sig
        self._cat_buttons = {}
        for w in self.frame_cats.winfo_children():
            w.destroy()

        # Empaquetar "Más ▾" primero a la derecha para que SIEMPRE quede visible y nunca se corte
        if ocultas:
            btn_mas = ctk.CTkButton(
                self.frame_cats, text=" Más ▾ ", height=36, width=68, corner_radius=T.RADIUS_PILL,
                font=T.font(11, "bold"),
                fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
                border_color=T.BORDER_SUBTLE, border_width=1,
                text_color=T.TEXT_PRIMARY,
            )
            btn_mas.configure(command=lambda b=btn_mas, o=ocultas: self._abrir_menu_mas_categorias(b, o))
            btn_mas.pack(side=tk.RIGHT, padx=(6, 0))

        max_chars = 14 if max_db >= 3 else 11
        for cat_nom in visibles:
            label_corto = (cat_nom[:max_chars] + "…") if len(cat_nom) > (max_chars + 1) else cat_nom
            b = ctk.CTkButton(
                self.frame_cats,
                text=f" {label_corto} ",
                compound="left",
                height=36,
                width=24,
                corner_radius=T.RADIUS_PILL,
                font=T.font(11, "bold"),
                border_width=0,
                command=lambda cn=cat_nom: self._seleccionar_categoria(cn),
            )
            b.pack(side=tk.LEFT, padx=(0, 6))
            if len(cat_nom) > (max_chars + 1):
                RondaTooltip(b, cat_nom)
            self._cat_buttons[cat_nom] = (b, label_corto)

        self._refrescar_estilos_categorias()

    def _refrescar_estilos_categorias(self):
        """Re-estiliza los chips existentes en < 1 ms sin destruir widgets."""
        if not self._cat_buttons:
            return
        ico_star = cargar_icono_ctk("star_gold", "solid", (14, 14))
        oscuro = T.is_dark()
        for cat_nom, (b, label_corto) in self._cat_buttons.items():
            activa = (cat_nom == self.categoria_activa)
            es_pop = (cat_nom == "Populares")
            if es_pop and activa and oscuro:
                chip_txt = f" ★ {label_corto} "
                chip_img = None
            elif es_pop and ico_star:
                chip_txt = f" {label_corto} "
                chip_img = ico_star
            else:
                chip_txt = f" {label_corto} "
                chip_img = None
            try:
                b.configure(
                    text=chip_txt,
                    image=chip_img,
                    fg_color=T.ACTIVE_BG if activa else T.NEUTRAL_BG,
                    hover_color=T.ACTIVE_HOVER if activa else T.NEUTRAL_HOVER,
                    text_color=T.ACTIVE_TEXT if activa else T.TEXT_PRIMARY,
                )
            except Exception:
                pass

    def _abrir_menu_mas_categorias(self, boton, categorias_extra):
        menu = tk.Menu(
            self.frame_cats, tearoff=0,
            bg=T.resolve(T.SURFACE_BG), fg=T.resolve(T.TEXT_PRIMARY),
            activebackground=T.resolve(T.SELECTED_BG), activeforeground=T.resolve(T.TEXT_PRIMARY),
        )
        for cat in categorias_extra:
            menu.add_command(label=cat, command=lambda c=cat: self._seleccionar_categoria(c))
        try:
            menu.tk_popup(boton.winfo_rootx(), boton.winfo_rooty() + boton.winfo_height() + 4)
        finally:
            menu.grab_release()

    def _seleccionar_categoria(self, cat_nom):
        if cat_nom == self.categoria_activa and not self._cache_dirty:
            return
        self.categoria_activa = cat_nom
        if cat_nom in self._cat_buttons:
            self._refrescar_estilos_categorias()
        else:
            self.actualizar_categorias_rapidas()
        self.pos_actualizar_lista_productos(self.entry_busca_pos.get())
        try:
            canvas = getattr(self.frame_botonera, "_parent_canvas", None)
            if canvas is not None:
                canvas.yview_moveto(0.0)
        except Exception:
            pass

    def _filtrar_productos_ram(self, filtro=""):
        self._asegurar_cache_catalogo()
        q = (filtro or "").strip().lower()
        if q:
            return [
                item for item in self._cache_productos
                if q in item[1].lower() or q in item[2].lower() or q in item[3].lower()
            ][:30]
        if self.categoria_activa in ("Populares", "⭐ Populares"):
            return self._cache_populares
        if self.categoria_activa == "Todas":
            return self._cache_productos[:36]
        cat_target = self.categoria_activa
        return [item for item in self._cache_productos if item[3] == cat_target][:36]

    def _crear_slot_tarjeta(self):
        """Crea UNA tarjeta ligera reutilizable (3 widgets CTk + labels nativos tk.Label)."""
        bg_hex = T.resolve(T.SURFACE_BG)
        card = ctk.CTkFrame(
            self.frame_botonera, height=140, corner_radius=T.RADIUS_PANEL,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1
        )
        card.pack_propagate(False)

        img_wrap = tk.Frame(card, width=66, bg=bg_hex, bd=0, highlightthickness=0)
        img_wrap.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 4), pady=9)
        img_wrap.pack_propagate(False)

        lbl_img = ctk.CTkLabel(img_wrap, text="", fg_color=T.SURFACE_BG, text_color=T.TEXT_MUTED)
        lbl_img.pack(expand=True)

        info = tk.Frame(card, bg=bg_hex, bd=0, highlightthickness=0)
        info.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(2, 10), pady=(10, 9))

        lbl_nom = tk.Label(
            info, text="", font=T.ctk_font(12, "bold"),
            bg=bg_hex, fg=T.resolve(T.TEXT_PRIMARY),
            anchor="w", justify=tk.LEFT, wraplength=138, bd=0, highlightthickness=0,
        )
        lbl_nom.pack(fill=tk.X, anchor="w")

        lbl_pres = tk.Label(
            info, text="", font=T.ctk_font(10),
            bg=bg_hex, fg=T.resolve(T.TEXT_MUTED),
            anchor="w", bd=0, highlightthickness=0,
        )
        lbl_pres.pack(fill=tk.X, anchor="w")

        lbl_stock = tk.Label(
            info, text="", font=T.ctk_font(10, "bold"),
            bg=bg_hex, fg=T.resolve(T.SUCCESS_TEXT),
            anchor="w", bd=0, highlightthickness=0,
        )
        lbl_stock.pack(fill=tk.X, anchor="w", pady=(1, 0))

        row_bottom = tk.Frame(info, bg=bg_hex, bd=0, highlightthickness=0)
        row_bottom.pack(side=tk.BOTTOM, fill=tk.X)

        lbl_precio = tk.Label(
            row_bottom, text="", font=T.ctk_font(14, "bold"),
            bg=bg_hex, fg=T.resolve(T.TEXT_PRIMARY),
            anchor="w", bd=0, highlightthickness=0,
        )
        lbl_precio.pack(side=tk.LEFT, anchor="s")

        slot = {
            "card": card,
            "img_wrap": img_wrap,
            "lbl_img": lbl_img,
            "info": info,
            "lbl_nom": lbl_nom,
            "lbl_pres": lbl_pres,
            "lbl_stock": lbl_stock,
            "row_bottom": row_bottom,
            "lbl_precio": lbl_precio,
            "payload": None,
            "sin_stock": False,
            "item_data": None,
            "visible": False,
            "grid_pos": None,
            "sig": None,
            "style_sig": None,
            "img_key": None,
        }

        def _on_click(_e=None, s=slot):
            if not s["sin_stock"] and s["payload"] is not None:
                self._agregar_rapido_click(*s["payload"])

        btn_plus = ctk.CTkButton(
            row_bottom, text="+", width=32, height=32, corner_radius=16,
            font=T.font(15, "bold"),
            fg_color=T.NEUTRAL_BG, hover_color=T.PRIMARY_BG, text_color=T.TEXT_PRIMARY,
            command=_on_click,
        )
        btn_plus.pack(side=tk.RIGHT)
        slot["btn_plus"] = btn_plus
        slot["tip_nom"] = RondaTooltip(lbl_nom, "")
        slot["tip_plus"] = RondaTooltip(btn_plus, "")

        for w in (card, img_wrap, lbl_img, info, lbl_nom, lbl_pres, lbl_stock, row_bottom, lbl_precio):
            w.bind("<Button-1>", _on_click)

        return slot

    def _pintar_slot_tarjeta(self, slot, item_data, r, c):
        pid, cod, nom, cat, precio, stock_real, stock_min, unidad, es_combo, img_ruta = item_data
        sin_stock = stock_real <= 0
        stock_bajo = (not sin_stock) and (stock_real <= stock_min)
        recien_agregado = (pid == self._ultimo_producto_id) and (not sin_stock)
        oscuro = T.is_dark()

        slot["item_data"] = item_data
        slot["sin_stock"] = sin_stock
        slot["payload"] = (pid, cod, nom, precio, img_ruta, cat, es_combo)

        if not slot["visible"] or slot["grid_pos"] != (r, c):
            slot["card"].grid(row=r, column=c, padx=6, pady=6, sticky="nsew")
            slot["visible"] = True
            slot["grid_pos"] = (r, c)

        sig = (pid, cod, nom, precio, stock_real, stock_min, recien_agregado, oscuro)
        if slot["sig"] == sig:
            return
        slot["sig"] = sig

        nom_limpio, presentacion = separar_nombre_presentacion(nom, unidad, es_combo)
        nom_visible = (nom_limpio[:34] + "…") if len(nom_limpio) > 35 else nom_limpio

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

        bg_hex = T.resolve(card_bg)
        style_sig = (sin_stock, recien_agregado, oscuro)
        style_changed = (slot["style_sig"] != style_sig)
        if style_changed:
            slot["style_sig"] = style_sig
            slot["card"].configure(fg_color=card_bg, border_color=card_bd, border_width=bd_w)
            slot["img_wrap"].configure(bg=bg_hex)
            slot["info"].configure(bg=bg_hex)
            slot["row_bottom"].configure(bg=bg_hex)
            slot["btn_plus"].configure(
                fg_color=T.PRIMARY_BG if recien_agregado else T.NEUTRAL_BG,
                hover_color=T.PRIMARY_HOVER if recien_agregado else T.PRIMARY_BG,
                text_color=T.PRIMARY_TEXT if recien_agregado else T.TEXT_PRIMARY,
                state="disabled" if sin_stock else "normal",
            )

        img_key = (img_ruta, nom, cat, es_combo)
        if slot["img_key"] != img_key:
            prod_img = cargar_imagen_producto_ctk(img_ruta, nom, cat, es_combo, tamano=(54, 96))
            slot["lbl_img"].configure(text="" if prod_img else "•", image=prod_img, fg_color=card_bg)
            slot["img_key"] = img_key
        elif style_changed:
            slot["lbl_img"].configure(fg_color=card_bg)

        txt_col = T.resolve(T.DANGER_TEXT if sin_stock else T.TEXT_PRIMARY)
        slot["lbl_nom"].configure(text=nom_visible, bg=bg_hex, fg=txt_col)
        slot["lbl_pres"].configure(text=presentacion, bg=bg_hex, fg=T.resolve(T.TEXT_MUTED))

        if sin_stock:
            stock_txt = "■ Agotado"
            stock_col = T.resolve(T.DANGER_TEXT)
        elif stock_bajo:
            stock_txt = f"▲ Stock: {stock_real}"
            stock_col = T.resolve(T.WARNING_TEXT)
        else:
            stock_txt = f"● Stock: {stock_real}"
            stock_col = T.resolve(T.SUCCESS_TEXT)

        slot["lbl_stock"].configure(text=stock_txt, bg=bg_hex, fg=stock_col)
        slot["lbl_precio"].configure(text=T.fmt_cop(precio), bg=bg_hex, fg=txt_col)

        slot["tip_nom"].text = f"{nom}\nRef: {cod or '---'} · ID #{pid} · Mín: {stock_min}"
        slot["tip_plus"].text = f"Agregar 1 × {nom}"

    def _actualizar_resaltado_tarjeta(self, prev_pid, new_pid):
        """Actualiza el borde dorado de SOLO 2 tarjetas en < 1 ms (sin reconstruir la grilla)."""
        for target_pid in (prev_pid, new_pid):
            if target_pid is None:
                continue
            slot = self._card_by_pid.get(target_pid)
            if slot is not None and slot["visible"] and slot["item_data"] is not None:
                slot["sig"] = None
                self._pintar_slot_tarjeta(slot, slot["item_data"], slot["grid_pos"][0], slot["grid_pos"][1])

    def _cargar_botonera(self, filtro=""):
        lista = self._filtrar_productos_ram(filtro)
        cols = max(2, self._grid_cols)
        self._card_by_pid = {}

        if not lista:
            for slot in self._card_pool:
                if slot["visible"]:
                    slot["card"].grid_remove()
                    slot["visible"] = False
            if self._lbl_empty_cat is None:
                self._lbl_empty_cat = ctk.CTkLabel(
                    self.frame_botonera,
                    text="No hay productos en esta vista.\nVe a Inventario para cargar el catálogo o crear productos.",
                    font=T.font(12, "italic"), text_color=T.TEXT_MUTED, justify=tk.CENTER
                )
            self._lbl_empty_cat.grid(row=0, column=0, columnspan=cols, pady=48)
            if hasattr(self.frame_botonera, "_refrescar_scroll"):
                self.frame_botonera.after_idle(self.frame_botonera._refrescar_scroll)
            return

        if self._lbl_empty_cat is not None:
            self._lbl_empty_cat.grid_remove()

        # Crecer el pool solo hasta el número de tarjetas necesario (nunca destruir!)
        while len(self._card_pool) < len(lista):
            self._card_pool.append(self._crear_slot_tarjeta())

        for idx, item_data in enumerate(lista):
            r = idx // cols
            c = idx % cols
            slot = self._card_pool[idx]
            self._pintar_slot_tarjeta(slot, item_data, r, c)
            self._card_by_pid[item_data[0]] = slot

        for idx in range(len(lista), len(self._card_pool)):
            slot = self._card_pool[idx]
            if slot["visible"]:
                slot["card"].grid_remove()
                slot["visible"] = False

        if hasattr(self.frame_botonera, "_refrescar_scroll"):
            self.frame_botonera.after_idle(self.frame_botonera._refrescar_scroll)

    def _agregar_rapido_click(self, pid, codigo, nombre, precio, imagen_ruta="", categoria="", es_combo=0):
        nota = self._nota_proxima
        self._nota_proxima = ""
        ok = self._agregar_item_directo(
            pid, codigo, nombre, float(precio), 1, nota,
            imagen_ruta=imagen_ruta, categoria=categoria, es_combo=es_combo
        )
        if ok:
            prev_pid = self._ultimo_producto_id
            self._ultimo_producto_id = pid
            self._mostrar_toast(pid=pid, texto_base="Producto agregado")
            if self.modo_vista == "botonera":
                self._actualizar_resaltado_tarjeta(prev_pid, pid)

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
        self._programar_fin_resaltado_plus()
        self.pos_actualizar_tabla_carrito()
        return True

    # ==========================================================
    # ACTUALIZACIÓN DEL CARRITO MODERNO ("PEDIDO ACTUAL" · POOLED)
    # ==========================================================
    def _crear_slot_carrito(self):
        """Crea UNA fila reutilizable del carrito (sin destruir widgets al sumar/restar)."""
        surf_hex = T.resolve(T.SURFACE_BG)
        container = tk.Frame(self.frame_carro_items, bg=surf_hex, bd=0, highlightthickness=0)

        row = ctk.CTkFrame(
            container, corner_radius=12,
            fg_color=T.SURFACE_BG, border_color=T.SURFACE_BG, border_width=0
        )
        row.pack(fill=tk.X, padx=3, pady=2)

        lbl_thumb = ctk.CTkLabel(row, text="", width=28, fg_color=T.SURFACE_BG)
        lbl_thumb.pack(side=tk.LEFT, padx=(6, 4), pady=5)

        lbl_sub = tk.Label(
            row, text="", font=T.ctk_font(12, "bold"),
            bg=surf_hex, fg=T.resolve(T.TEXT_PRIMARY),
            width=8, anchor="e", bd=0, highlightthickness=0,
        )
        lbl_sub.pack(side=tk.RIGHT, padx=(3, 8))

        stepper = ctk.CTkFrame(
            row, height=28, corner_radius=8,
            fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_SUBTLE, border_width=1
        )
        stepper.pack(side=tk.RIGHT, padx=3, pady=6)

        slot = {
            "container": container,
            "row": row,
            "lbl_thumb": lbl_thumb,
            "lbl_sub": lbl_sub,
            "stepper": stepper,
            "idx": 0,
            "mapped": False,
            "sig": None,
            "img_key": None,
        }

        btn_minus = ctk.CTkButton(
            stepper, text="−", width=24, height=24, corner_radius=6,
            fg_color="transparent", hover_color=T.DANGER_SOFT_BG,
            text_color=T.TEXT_PRIMARY, font=T.font(12, "bold"),
            command=lambda s=slot: self._ajustar_item_por_indice(s["idx"], -1),
        )
        btn_minus.pack(side=tk.LEFT, padx=(2, 0), pady=2)

        lbl_qty = tk.Label(
            stepper, text="1", width=2, font=T.ctk_font(11, "bold"),
            bg=T.resolve(T.SURFACE_SUBTLE), fg=T.resolve(T.TEXT_PRIMARY),
            bd=0, highlightthickness=0,
        )
        lbl_qty.pack(side=tk.LEFT)

        btn_plus = ctk.CTkButton(
            stepper, text="+", width=24, height=24, corner_radius=6,
            fg_color="transparent", hover_color=T.ACCENT_SOFT_BG,
            text_color=T.TEXT_PRIMARY, font=T.font(12, "bold"),
            command=lambda s=slot: self._ajustar_item_por_indice(s["idx"], 1),
        )
        btn_plus.pack(side=tk.LEFT, padx=(0, 2), pady=2)

        mid = tk.Frame(row, bg=surf_hex, bd=0, highlightthickness=0)
        mid.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, pady=5)

        top_mid = tk.Frame(mid, bg=surf_hex, bd=0, highlightthickness=0)
        top_mid.pack(fill=tk.X)

        lbl_n = tk.Label(
            top_mid, text="", font=T.ctk_font(11, "bold"),
            bg=surf_hex, fg=T.resolve(T.TEXT_PRIMARY),
            anchor="w", bd=0, highlightthickness=0,
        )
        lbl_n.pack(side=tk.LEFT)

        pill = ctk.CTkFrame(top_mid, corner_radius=7, fg_color=T.GOLD, height=18)
        tk.Label(
            pill, text="+1", font=T.ctk_font(9, "bold"),
            bg=T.GOLD, fg=T.ON_GOLD, bd=0, highlightthickness=0,
        ).pack(padx=5)

        lbl_u = tk.Label(
            mid, text="", font=T.ctk_font(10),
            bg=surf_hex, fg=T.resolve(T.TEXT_MUTED),
            anchor="w", bd=0, highlightthickness=0,
        )
        lbl_u.pack(fill=tk.X)

        sep = tk.Frame(container, height=1, bg=T.resolve(T.BORDER_SUBTLE), bd=0, highlightthickness=0)

        slot.update({
            "lbl_qty": lbl_qty,
            "mid": mid,
            "top_mid": top_mid,
            "lbl_n": lbl_n,
            "pill": pill,
            "pill_visible": False,
            "lbl_u": lbl_u,
            "sep": sep,
            "sep_visible": False,
            "tip": RondaTooltip(lbl_n, ""),
        })

        def _abrir(_e=None, s=slot):
            self._abrir_detalle_linea(s["idx"])

        for w in (lbl_thumb, mid, top_mid, lbl_n, lbl_u, lbl_sub):
            w.bind("<Button-1>", _abrir)

        return slot

    def pos_actualizar_tabla_carrito(self):
        total_acumulado = 0.0
        total_uds = 0
        surf_hex = T.resolve(T.SURFACE_BG)
        oscuro = T.is_dark()

        if not self.app.carrito:
            for slot in self._cart_row_pool:
                if slot["mapped"]:
                    slot["container"].pack_forget()
                    slot["mapped"] = False
            if self._cart_empty_box is None:
                self._cart_empty_box = tk.Frame(self.frame_carro_items, bg=surf_hex, bd=0, highlightthickness=0)
                self._cart_empty_lbl = tk.Label(
                    self._cart_empty_box,
                    text="Tu pedido está vacío\nHaz clic en un producto o escanea su código",
                    font=T.ctk_font(11), bg=surf_hex, fg=T.resolve(T.TEXT_MUTED), justify=tk.CENTER,
                )
                self._cart_empty_lbl.pack(expand=True, pady=36)
            else:
                self._cart_empty_box.configure(bg=surf_hex)
                self._cart_empty_lbl.configure(bg=surf_hex, fg=T.resolve(T.TEXT_MUTED))
            if not self._cart_empty_visible:
                self._cart_empty_box.pack(expand=True, fill=tk.BOTH)
                self._cart_empty_visible = True
        else:
            if self._cart_empty_box is not None and self._cart_empty_visible:
                self._cart_empty_box.pack_forget()
                self._cart_empty_visible = False

            n_items = len(self.app.carrito)
            while len(self._cart_row_pool) < n_items:
                self._cart_row_pool.append(self._crear_slot_carrito())

            border_hex = T.resolve(T.BORDER_SUBTLE)
            txt_pri = T.resolve(T.TEXT_PRIMARY)
            txt_mut = T.resolve(T.TEXT_MUTED)

            for idx, item in enumerate(self.app.carrito):
                total_item = item["precio"] * item["cantidad"]
                total_acumulado += total_item
                total_uds += int(item["cantidad"])
                clave = (item["id"], item.get("nota", ""), item["precio"])
                es_ultimo = (clave == self._ultimo_carro_clave)
                show_pill = es_ultimo and self._badge_plus_activo
                show_sep = (idx < n_items - 1) and (not es_ultimo)

                slot = self._cart_row_pool[idx]
                slot["idx"] = idx
                if not slot["mapped"]:
                    slot["container"].configure(bg=surf_hex)
                    slot["container"].pack(fill=tk.X)
                    slot["mapped"] = True

                sig = (
                    item["id"], item["nombre"], item["precio"], item["cantidad"],
                    item.get("nota", ""), es_ultimo, show_pill, show_sep, oscuro,
                )
                if slot["sig"] == sig:
                    continue
                slot["sig"] = sig

                row_bg = T.HIGHLIGHT_BG if es_ultimo else T.SURFACE_BG
                row_bd = T.HIGHLIGHT_BORDER if es_ultimo else T.SURFACE_BG
                row_bg_hex = T.resolve(row_bg)
                step_bg = T.SURFACE_BG if es_ultimo else T.SURFACE_SUBTLE
                step_bg_hex = T.resolve(step_bg)

                slot["container"].configure(bg=surf_hex)
                slot["row"].configure(fg_color=row_bg, border_color=row_bd, border_width=1 if es_ultimo else 0)
                slot["stepper"].configure(fg_color=step_bg)
                slot["lbl_qty"].configure(text=str(item["cantidad"]), bg=step_bg_hex, fg=txt_pri)
                slot["lbl_sub"].configure(text=T.fmt_cop(total_item), bg=row_bg_hex, fg=txt_pri)
                slot["mid"].configure(bg=row_bg_hex)
                slot["top_mid"].configure(bg=row_bg_hex)

                img_key = (item.get("imagen_ruta", ""), item["nombre"], item.get("categoria", ""), item.get("es_combo", 0))
                if slot["img_key"] != img_key:
                    thumb = cargar_imagen_producto_ctk(*img_key, tamano=(24, 34))
                    slot["lbl_thumb"].configure(text="" if thumb else "•", image=thumb, fg_color=row_bg)
                    slot["img_key"] = img_key
                else:
                    slot["lbl_thumb"].configure(fg_color=row_bg)

                nom_limpio, _pres = separar_nombre_presentacion(item["nombre"], "", item.get("es_combo", 0))
                nom_corto = (nom_limpio[:21] + "…") if len(nom_limpio) > 22 else nom_limpio
                slot["lbl_n"].configure(text=nom_corto, bg=row_bg_hex, fg=txt_pri)

                if show_pill and not slot["pill_visible"]:
                    slot["pill"].pack(side=tk.LEFT, padx=(5, 0))
                    slot["pill_visible"] = True
                elif not show_pill and slot["pill_visible"]:
                    slot["pill"].pack_forget()
                    slot["pill_visible"] = False

                sub_txt = f"{T.fmt_cop(item['precio'])} c/u"
                if item.get("nota"):
                    nota_corta = (item["nota"][:18] + "…") if len(item["nota"]) > 19 else item["nota"]
                    sub_txt += f" · {nota_corta}"
                slot["lbl_u"].configure(text=sub_txt, bg=row_bg_hex, fg=txt_mut)
                slot["tip"].text = f"{item['nombre']}\nRef: {item.get('codigo') or '---'} · ID #{item['id']}\nClic para editar nota o quitar línea"

                slot["sep"].configure(bg=border_hex)
                if show_sep and not slot["sep_visible"]:
                    slot["sep"].pack(fill=tk.X, padx=10)
                    slot["sep_visible"] = True
                elif not show_sep and slot["sep_visible"]:
                    slot["sep"].pack_forget()
                    slot["sep_visible"] = False

            for idx in range(n_items, len(self._cart_row_pool)):
                slot = self._cart_row_pool[idx]
                if slot["mapped"]:
                    slot["container"].pack_forget()
                    slot["mapped"] = False

        try:
            desc = max(0.0, float((self.entry_descuento.get() or "0").replace(",", "").replace(".", "")))
            prop = max(0.0, float((self.entry_propina.get() or "0").replace(",", "").replace(".", "")))
        except ValueError:
            desc, prop = 0.0, 0.0

        if desc > 0:
            self.btn_descuento.configure(
                text=f" Desc -{T.fmt_cop(desc)}",
                fg_color=T.PAY_ACTIVE_BG, border_color=T.PAY_ACTIVE_BORDER, text_color=T.PAY_ACTIVE_TEXT
            )
        else:
            self.btn_descuento.configure(
                text=" Descuento",
                fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, text_color=T.TEXT_PRIMARY
            )

        if prop > 0:
            self.btn_propina.configure(
                text=f" Prop +{T.fmt_cop(prop)}",
                fg_color=T.PAY_ACTIVE_BG, border_color=T.PAY_ACTIVE_BORDER, text_color=T.PAY_ACTIVE_TEXT
            )
        else:
            self.btn_propina.configure(
                text=" Propina",
                fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, text_color=T.TEXT_PRIMARY
            )

        total_final = max(0.0, total_acumulado - desc) + prop
        self.lbl_total_pos.configure(text=T.fmt_cop(total_final))
        self.lbl_resumen_movil.configure(text=f"{total_uds} uds · {T.fmt_cop(total_final)}")
        if hasattr(self.frame_carro_items, "_refrescar_scroll"):
            self.frame_carro_items.after_idle(self.frame_carro_items._refrescar_scroll)
        return total_final

    def _ajustar_item_por_indice(self, idx, delta):
        if not (0 <= idx < len(self.app.carrito)):
            return
        item = self.app.carrito[idx]
        nueva = item["cantidad"] + delta
        if nueva <= 0:
            prev_pid = self._ultimo_producto_id
            self.app.carrito.pop(idx)
            if not self.app.carrito:
                self._ultimo_carro_clave = None
                self._ultimo_producto_id = None
                self._actualizar_resaltado_tarjeta(prev_pid, None)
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
            prev_pid = self._ultimo_producto_id
            self.app.carrito = []
            self._ultimo_carro_clave = None
            self._ultimo_producto_id = None
            self.pos_actualizar_tabla_carrito()
            if self.modo_vista == "botonera":
                self._actualizar_resaltado_tarjeta(prev_pid, None)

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
                self.lbl_estado_nube.configure(text=f"● Nube OK ({sync.ultimo_intento})", text_color=T.SUCCESS_TEXT)
            elif estado == "Sincronizando...":
                self.lbl_estado_nube.configure(text="▲ Pendiente de sincronización...", text_color=T.WARNING_TEXT)
            elif estado == "Error de conexión":
                self.lbl_estado_nube.configure(text="■ Error nube (Local activo)", text_color=T.DANGER_TEXT)
            else:
                self.lbl_estado_nube.configure(text="Modo local", text_color=T.TEXT_MUTED)
            self.app.root.after(5000, self.actualizar_estado_nube)
        except (tk.TclError, RuntimeError):
            pass

    def pos_actualizar_lista_productos(self, filtro="", forzar_bd=False):
        if forzar_bd:
            self._cache_dirty = True
        if self.modo_vista == "botonera":
            self._cargar_botonera(filtro)
            return
        # Vista tabla perezosa: solo se llena cuando el usuario está viendo la tabla
        for item in self.tabla_pos_prod.get_children():
            self.tabla_pos_prod.delete(item)
        productos = self._filtrar_productos_ram(filtro)
        for p in productos:
            self.tabla_pos_prod.insert("", tk.END, values=(p[0], p[1] or "---", p[2], T.fmt_cop(p[4]), p[5]))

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
                f"Rebajar precio de {T.fmt_cop(self.app.selected_sell_price)} a {T.fmt_cop(precio_venta)} requiere autorización de Administrador."
            )
            if not ok_adm:
                return

        if precio_venta < self.app.selected_cost_price:
            if not messagebox.askyesno(
                "⚠️ Advertencia de Pérdidas",
                f"El precio ({T.fmt_cop(precio_venta)}) es menor al costo ({T.fmt_cop(self.app.selected_cost_price)}).\n¿Continuar de todas formas?"
            ):
                return

        item_sel = self.tabla_pos_prod.item(seleccion[0])["values"]
        nota = self.entry_nota_pos.get().strip()
        if self._agregar_item_directo(int(item_sel[0]), item_sel[1], item_sel[2], precio_venta, cantidad, nota):
            self.entry_cant_pos.delete(0, tk.END)
            self.entry_cant_pos.insert(0, "1")
            self.entry_nota_pos.delete(0, tk.END)
            self._mostrar_toast(pid=int(item_sel[0]), texto_base="Producto agregado")

    def enviar_carrito_a_mesa(self):
        """Transfiere los productos del pedido de mostrador a una Mesa o Barra abierta."""
        if not self.app.carrito:
            messagebox.showwarning("Pedido vacío", "Agrega productos primero para enviarlos a una mesa.")
            return

        mesas = database.obtener_mesas()
        if not mesas:
            messagebox.showinfo("Mesas", "No hay mesas configuradas.")
            return

        win = crear_dialogo(self.app.root, "Enviar Pedido a Mesa / Cuenta", 380, 230, focus_restore=self.entry_busca_pos)

        ctk.CTkLabel(
            win, text="Selecciona Mesa / Barra / Domicilio:",
            font=T.font(12, "bold"), text_color=T.TEXT_PRIMARY
        ).pack(pady=(18, 10))
        opciones = [f"{m['id']} - {m['nombre']} ({m['estado']})" for m in mesas]
        combo = ctk.CTkComboBox(
            win, values=opciones, width=300, height=38,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY
        )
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
            self.invalidar_cache_catalogo()
            self.pos_actualizar_tabla_carrito()
            win._cerrar_seguro()
            messagebox.showinfo("Enviado", f"Productos cargados a {combo.get().split(' - ')[1]}.")
            if hasattr(self.app, "mesas_controller"):
                self.app.mesas_controller.seleccionar_mesa(mesa_id)
                self.app.notebook.set(" 🍻 Mesas y Barra ")
                self.app.on_tab_changed()

        ctk.CTkButton(
            win, text="Cargar a Cuenta", fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER,
            text_color=T.PRIMARY_TEXT, height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL,
            font=T.font(12, "bold"), command=confirmar
        ).pack(fill=tk.X, padx=40, pady=16)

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
                f"Total: {T.fmt_cop(total)}\nDividido entre {personas} personas:\n\nCada uno paga: {T.fmt_cop(por_persona)}"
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
        if self._procesando_cobro:
            return
        if not self.app.carrito:
            messagebox.showwarning("Pedido vacío", "No hay productos en el pedido para cobrar.")
            return

        self._procesando_cobro = True
        self.lbl_cobrar.configure(text="Procesando…")
        self.btn_cobrar_card.configure(fg_color=T.AMBER)

        try:
            try:
                descuento = max(0.0, float((self.entry_descuento.get() or "0").replace(",", "").replace(".", "")))
                propina = max(0.0, float((self.entry_propina.get() or "0").replace(",", "").replace(".", "")))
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
        finally:
            self._procesando_cobro = False
            try:
                self.lbl_cobrar.configure(text="Cobrar  →")
                self.btn_cobrar_card.configure(fg_color=T.PRIMARY_BG)
                self.entry_busca_pos.focus_set()
            except Exception:
                pass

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
        self.pos_actualizar_lista_productos("", forzar_bd=True)
        self.entry_busca_pos.focus_set()

    def pos_on_busca_enter(self, event):
        if self._busca_after_id is not None:
            try:
                self.app.root.after_cancel(self._busca_after_id)
            except Exception:
                pass
            self._busca_after_id = None

        busqueda = self.entry_busca_pos.get().strip()
        if not busqueda:
            return
        self._asegurar_cache_catalogo()
        q = busqueda.lower()
        prods = [
            item for item in self._cache_productos
            if q in item[1].lower() or q in item[2].lower() or q in item[3].lower()
        ]
        if not prods:
            return
        exacto = next((p for p in prods if str(p[1] or "").strip().lower() == q), None)
        elegido = exacto or (prods[0] if len(prods) == 1 else None)
        if elegido:
            self._agregar_rapido_click(
                elegido[0], elegido[1], elegido[2], float(elegido[4]),
                elegido[9], elegido[3], elegido[8]
            )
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
