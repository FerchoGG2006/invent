"""
Módulo de Mesas, Barra y Domicilios (Cuentas Abiertas) para Estancos y Resto-bares:
- Mapa visual de tarjetas (Libre / Ocupada / Domicilio en curso) con tiempo y acumulado en vivo
- Adición rápida por buscador/lector o botones rápidos de productos + notas de preparación
- Impresión de Comandas a Barra/Cocina (solo ítems nuevos, sin precios)
- Impresión o envío por WhatsApp de Pre-cuenta (con propina voluntaria sugerida 10%)
- Mover/Unir cuentas, Dividir cuenta (por personas o cobro parcial por ítems)
- Cobro final integrado con cobro_modal.py (vueltas, Nequi, Daviplata, Mixto, Fiado)
"""
import datetime
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import customtkinter as ctk
import database
from utils.tickets import generar_texto_comanda, generar_texto_precuenta, abrir_whatsapp
from utils.branding import BRAND_DARK, BRAND_GOLD_LIGHT
from utils import theme as T
from utils.ui_components import aplicar_tags_treeview, crear_dialogo, mejorar_scroll_frame
from modules.cobro_modal import mostrar_modal_cobro


class MesasTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_mesas
        self.filtro_tipo = "Todas"
        self.mesa_seleccionada_id = None
        self.mesa_actual = None
        self.items_mesa_actual = []
        self._mesa_card_pool = []
        self._mesa_slot_by_id = {}
        self._lbl_empty_mesas = None
        self._quick_btn_pool = []
        self._lbl_empty_quick = None
        self._busca_mesa_after_id = None
        self.construir_tab()
        self.refrescar_todo()

    def construir_tab(self):
        # ============================================
        # PANEL IZQUIERDO: MAPA DE MESAS / BARRA / DOMICILIOS
        # ============================================
        frame_izq = ctk.CTkFrame(
            self.tab, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL
        )
        frame_izq.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(16, 8), pady=16)

        # Barra superior de acciones
        top_izq = ctk.CTkFrame(frame_izq, fg_color="transparent")
        top_izq.pack(fill=tk.X, padx=16, pady=(14, 8))

        ctk.CTkLabel(top_izq, text="Mesas y barra", font=T.font(20, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        ctk.CTkButton(
            top_izq, text="+ Domicilio", width=106, height=34, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"), command=self.modal_nuevo_domicilio
        ).pack(side=tk.RIGHT, padx=(4, 0))

        ctk.CTkButton(
            top_izq, text="+ Mesa / Barra", width=112, height=34, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"), command=self.modal_nueva_mesa
        ).pack(side=tk.RIGHT, padx=4)

        # Filtros por tipo
        frame_filtros = ctk.CTkFrame(frame_izq, fg_color="transparent")
        frame_filtros.pack(fill=tk.X, padx=16, pady=(0, 8))

        self.btns_filtro = {}
        for clave, texto in [("Todas", "Todas"), ("Mesa", "Mesas"), ("Barra", "Barra"), ("Domicilio", "Domicilios")]:
            b = ctk.CTkButton(
                frame_filtros, text=texto, height=32, width=84, corner_radius=T.RADIUS_PILL, font=T.font(10, "bold"),
                border_width=0, command=lambda c=clave: self.cambiar_filtro(c)
            )
            b.pack(side=tk.LEFT, padx=(0, 6))
            self.btns_filtro[clave] = b

        self.lbl_resumen_mesas = ctk.CTkLabel(frame_filtros, text="", font=T.font(10, "bold"), text_color=T.TEXT_MUTED)
        self.lbl_resumen_mesas.pack(side=tk.RIGHT)

        # Grid scrollable de tarjetas de mesas
        self.frame_cards = ctk.CTkScrollableFrame(frame_izq, fg_color=T.SURFACE_SUBTLE, corner_radius=12)
        mejorar_scroll_frame(self.frame_cards, ancho=8)
        self.frame_cards.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 16))
        for c in range(3):
            self.frame_cards.columnconfigure(c, weight=1, uniform="mesacol")

        # ============================================
        # PANEL DERECHO: DETALLE DE CUENTA ABIERTA
        # ============================================
        frame_der = ctk.CTkFrame(
            self.tab, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL, width=520
        )
        frame_der.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(8, 16), pady=16)

        # Encabezado cuenta seleccionada (diferencia ver cuenta vs cargar pedido)
        hdr_der = ctk.CTkFrame(frame_der, fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
        hdr_der.pack(fill=tk.X, padx=14, pady=(12, 6))

        hdr_top = ctk.CTkFrame(hdr_der, fg_color="transparent")
        hdr_top.pack(fill=tk.X, padx=12, pady=(8, 2))
        self.btn_editar_mesa = ctk.CTkButton(
            hdr_top, text="Datos", width=66, height=28, corner_radius=8,
            fg_color=T.SURFACE_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_STRONG, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"), command=self.modal_editar_datos_mesa
        )
        self.btn_editar_mesa.pack(side=tk.RIGHT, padx=(8, 0))

        self.lbl_mesa_titulo = ctk.CTkLabel(
            hdr_top, text="Selecciona una Mesa o Domicilio", font=T.font(14, "bold"),
            text_color=T.TEXT_PRIMARY, anchor="w"
        )
        self.lbl_mesa_titulo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.lbl_mesa_sub = ctk.CTkLabel(
            hdr_der, text="Haz clic en una tarjeta a la izquierda para consultar o cargar rondas.",
            font=T.font(10), text_color=T.TEXT_MUTED, anchor="w", justify=tk.LEFT, wraplength=340
        )
        self.lbl_mesa_sub.pack(fill=tk.X, padx=12, pady=(0, 8))

        # Buscador rápido y nota para agregar productos a la cuenta activa
        frame_add = ctk.CTkFrame(frame_der, fg_color="transparent")
        frame_add.pack(fill=tk.X, padx=14, pady=3)

        self.entry_busca_mesa = ctk.CTkEntry(
            frame_add, placeholder_text="Cargar producto (código o nombre)...", placeholder_text_color=T.TEXT_MUTED,
            height=34, corner_radius=T.RADIUS_CONTROL, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG,
            text_color=T.TEXT_PRIMARY, font=T.font(10)
        )
        self.entry_busca_mesa.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        self.entry_busca_mesa.bind("<KeyRelease>", self._on_busca_mesa_keyrelease)
        self.entry_busca_mesa.bind("<Return>", self.agregar_por_enter_mesa)

        self.entry_cant_mesa = ctk.CTkEntry(
            frame_add, width=44, height=34, justify="center", corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY, font=T.font(10, "bold")
        )
        self.entry_cant_mesa.insert(0, "1")
        self.entry_cant_mesa.pack(side=tk.LEFT, padx=(0, 4))

        self.entry_nota_mesa = ctk.CTkEntry(
            frame_add, width=116, height=34, placeholder_text="Nota (fría...)", placeholder_text_color=T.TEXT_MUTED,
            corner_radius=T.RADIUS_CONTROL, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG,
            text_color=T.TEXT_PRIMARY, font=T.font(10)
        )
        self.entry_nota_mesa.pack(side=tk.RIGHT)

        # Botones rápidos de productos (2 columnas cómodas, 1 clic suma a la mesa)
        self.frame_quick_mesa = ctk.CTkScrollableFrame(frame_der, height=84, fg_color=T.SURFACE_SUBTLE, corner_radius=10)
        mejorar_scroll_frame(self.frame_quick_mesa, ancho=7)
        self.frame_quick_mesa.pack(fill=tk.X, padx=14, pady=(2, 4))
        for c in range(2):
            self.frame_quick_mesa.columnconfigure(c, weight=1, uniform="qmesa")

        # Controles inferiores anclados con side=BOTTOM ANTES de la tabla (SIEMPRE visibles)
        fila_ops2 = ctk.CTkFrame(frame_der, fg_color="transparent")
        fila_ops2.pack(side=tk.BOTTOM, fill=tk.X, padx=14, pady=(4, 12))

        ctk.CTkButton(fila_ops2, text="Dividir", width=76, height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"), command=self.modal_dividir_cuenta).pack(side=tk.LEFT, padx=(0, 4))
        ctk.CTkButton(fila_ops2, text="Liberar", width=70, height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT, font=T.font(10, "bold"), command=self.cancelar_liberar_mesa).pack(side=tk.LEFT, padx=3)
        ctk.CTkButton(fila_ops2, text="Cobrar  →  F12", width=10, height=T.HEIGHT_BUTTON, corner_radius=12, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(12, "bold"), command=self.cobrar_mesa_completa).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(4, 0))

        fila_ops1 = ctk.CTkFrame(frame_der, fg_color="transparent")
        fila_ops1.pack(side=tk.BOTTOM, fill=tk.X, padx=14, pady=2)

        ctk.CTkButton(fila_ops1, text="Comanda", width=10, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"), command=self.enviar_comanda).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        ctk.CTkButton(fila_ops1, text="Pre-cuenta", width=10, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"), command=self.emitir_precuenta).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
        ctk.CTkButton(fila_ops1, text="Mover / Unir", width=10, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"), command=self.modal_mover_unir).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(3, 0))

        fila_linea = ctk.CTkFrame(frame_der, fg_color="transparent")
        fila_linea.pack(side=tk.BOTTOM, fill=tk.X, padx=14, pady=(4, 3))

        ctk.CTkButton(fila_linea, text="+1", width=40, height=32, corner_radius=8, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=lambda: self.ajustar_item_sel(1)).pack(side=tk.LEFT, padx=(0, 3))
        ctk.CTkButton(fila_linea, text="−1", width=40, height=32, corner_radius=8, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=lambda: self.ajustar_item_sel(-1)).pack(side=tk.LEFT, padx=3)
        ctk.CTkButton(fila_linea, text="Quitar", width=66, height=32, corner_radius=8, fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT, font=T.font(10, "bold"), command=self.quitar_item_sel).pack(side=tk.LEFT, padx=3)

        self.lbl_total_mesa = ctk.CTkLabel(fila_linea, text="Total: $0", font=T.font(18, "bold"), text_color=T.TEXT_PRIMARY)
        self.lbl_total_mesa.pack(side=tk.RIGHT)

        # Tabla de ítems consumidos en la cuenta (llena el espacio central flexible con scroll H + V)
        frame_tbl = ctk.CTkFrame(frame_der, fg_color="transparent")
        frame_tbl.pack(fill=tk.BOTH, expand=True, padx=14, pady=4)

        cols = ("item_id", "cmd", "nombre", "cant", "precio", "subtotal", "nota")
        self.tabla_items = ttk.Treeview(frame_tbl, columns=cols, show="headings", height=6)
        hdrs = [("ID", 32), ("Cmd", 58), ("Producto", 140), ("Cant", 42), ("Unit.", 68), ("Total", 74), ("Nota", 82)]
        for c, (t, w) in zip(cols, hdrs):
            self.tabla_items.heading(c, text=t)
            anc = tk.E if c in ("precio", "subtotal", "cant") else (tk.W if c in ("nombre", "nota") else tk.CENTER)
            self.tabla_items.column(c, width=w, minwidth=32, anchor=anc)

        scroll_y = ttk.Scrollbar(frame_tbl, orient=tk.VERTICAL, command=self.tabla_items.yview)
        scroll_x = ttk.Scrollbar(frame_tbl, orient=tk.HORIZONTAL, command=self.tabla_items.xview)
        self.tabla_items.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.tabla_items.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)

        aplicar_tags_treeview(self.tabla_items)

        self.cambiar_filtro("Todas")

    def _on_busca_mesa_keyrelease(self, _event=None):
        if self._busca_mesa_after_id is not None:
            try:
                self.app.root.after_cancel(self._busca_mesa_after_id)
            except Exception:
                pass
        self._busca_mesa_after_id = self.app.root.after(
            85, lambda: self._ejecutar_busca_mesa_debounced()
        )

    def _ejecutar_busca_mesa_debounced(self):
        self._busca_mesa_after_id = None
        self.actualizar_botones_rapidos_mesa(self.entry_busca_mesa.get())

    def refrescar_tema(self):
        """Actualiza colores de labels nativos dentro de tarjetas de mesas al cambiar Día/Noche."""
        for slot in self._mesa_card_pool:
            slot["sig"] = None
            if slot.get("visible") and slot.get("mesa_data") is not None:
                self._pintar_slot_mesa(slot, slot["mesa_data"], slot["grid_pos"][0], slot["grid_pos"][1])

    def _notificar_cambio_stock_pos(self):
        if hasattr(self.app, "pos_controller") and hasattr(self.app.pos_controller, "invalidar_cache_catalogo"):
            self.app.pos_controller.invalidar_cache_catalogo()

    def cambiar_filtro(self, tipo):
        self.filtro_tipo = tipo
        for k, b in self.btns_filtro.items():
            if k == tipo:
                b.configure(fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT)
            else:
                b.configure(fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, text_color=T.TEXT_PRIMARY)
        self.cargar_tarjetas_mesas()

    def refrescar_todo(self):
        self.cargar_tarjetas_mesas()
        self.actualizar_botones_rapidos_mesa(self.entry_busca_mesa.get() if hasattr(self, "entry_busca_mesa") else "")
        if self.mesa_seleccionada_id:
            self.seleccionar_mesa(self.mesa_seleccionada_id, refrescar_tarjetas=False)

    def _tiempo_transcurrido(self, fecha_str):
        if not fecha_str:
            return ""
        try:
            dt = datetime.datetime.strptime(str(fecha_str)[:19], "%Y-%m-%d %H:%M:%S")
            mins = max(0, int((datetime.datetime.now() - dt).total_seconds() // 60))
            if mins < 60:
                return f"{mins} min"
            return f"{mins // 60}h {mins % 60}m"
        except Exception:
            return ""

    def _crear_slot_mesa(self):
        """Crea una tarjeta de mesa reutilizable (1 CTkFrame + 3 tk.Label ligeros)."""
        bg_hex = T.resolve(T.SURFACE_BG)
        card = ctk.CTkFrame(
            self.frame_cards, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12
        )
        l1 = tk.Label(
            card, text="", font=T.ctk_font(14, "bold"),
            bg=bg_hex, fg=T.resolve(T.TEXT_PRIMARY),
            anchor="w", justify=tk.LEFT, wraplength=130, bd=0, highlightthickness=0,
        )
        l1.pack(fill=tk.X, padx=10, pady=(10, 2))

        l2 = tk.Label(
            card, text="", font=T.ctk_font(15, "bold"),
            bg=bg_hex, fg=T.resolve(T.SUCCESS_TEXT),
            anchor="w", bd=0, highlightthickness=0,
        )
        l2.pack(fill=tk.X, padx=10, pady=(2, 4))

        l3 = tk.Label(
            card, text="", font=T.ctk_font(9),
            bg=bg_hex, fg=T.resolve(T.TEXT_SECONDARY),
            anchor="w", justify=tk.LEFT, wraplength=132, bd=0, highlightthickness=0,
        )

        slot = {
            "card": card,
            "l1": l1,
            "l2": l2,
            "l3": l3,
            "l3_visible": False,
            "mesa_id": None,
            "mesa_data": None,
            "visible": False,
            "grid_pos": None,
            "sig": None,
            "style_sig": None,
        }

        def _click(_e=None, s=slot):
            if s["mesa_id"] is not None:
                self.seleccionar_mesa(s["mesa_id"], refrescar_tarjetas=False)

        for w in (card, l1, l2, l3):
            w.bind("<Button-1>", _click)
        return slot

    def _pintar_slot_mesa(self, slot, m, r, c):
        seleccionada = (m["id"] == self.mesa_seleccionada_id)
        oscuro = T.is_dark()
        slot["mesa_id"] = m["id"]
        slot["mesa_data"] = m

        if not slot["visible"] or slot["grid_pos"] != (r, c):
            slot["card"].grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
            slot["visible"] = True
            slot["grid_pos"] = (r, c)

        tiempo = self._tiempo_transcurrido(m["fecha_apertura"]) if m["estado"] == "Ocupada" else ""
        sig = (
            m["id"], m["nombre"], m["tipo"], m["estado"], m["subtotal"], m["costo_domicilio"],
            m["cliente_nombre"], m["mesero"], m["total_items"], m["pendientes_comanda"],
            tiempo, seleccionada, oscuro,
        )
        if slot["sig"] == sig:
            return
        slot["sig"] = sig

        if m["estado"] == "Ocupada":
            bg_card = T.SELECTED_BG
            border_col = T.FOCUS_RING if seleccionada else T.ACCENT_SOFT_BORDER
        else:
            bg_card = T.SURFACE_BG
            border_col = T.FOCUS_RING if seleccionada else T.BORDER_SUBTLE

        border_w = 2 if seleccionada else 1
        bg_hex = T.resolve(bg_card)

        style_sig = (m["estado"] == "Ocupada", seleccionada, oscuro)
        if slot["style_sig"] != style_sig:
            slot["card"].configure(fg_color=bg_card, border_color=border_col, border_width=border_w)
            slot["style_sig"] = style_sig
        prefijo = "Domicilio · " if m["tipo"] == "Domicilio" else ""
        slot["l1"].configure(text=f"{prefijo}{m['nombre']}", bg=bg_hex, fg=T.resolve(T.TEXT_PRIMARY))

        if m["estado"] == "Ocupada":
            tot_m = m["subtotal"] + m["costo_domicilio"]
            estado_lbl = "En ruta" if m["tipo"] == "Domicilio" else "Ocupada"
            detalle_top = m["cliente_nombre"] or m["mesero"] or estado_lbl
            badge_cmd = f" · {m['pendientes_comanda']} sin cmd" if m["pendientes_comanda"] > 0 else ""
            slot["l2"].configure(text=T.fmt_cop(tot_m), font=T.ctk_font(15, "bold"), bg=bg_hex, fg=T.resolve(T.WARNING_TEXT))
            slot["l2"].pack_configure(pady=(0, 0))
            slot["l3"].configure(
                text=f"▲ {estado_lbl} · {detalle_top[:14]}\n{m['total_items']} uds · {tiempo}{badge_cmd}",
                bg=bg_hex, fg=T.resolve(T.TEXT_SECONDARY),
            )
            if not slot["l3_visible"]:
                slot["l3"].pack(fill=tk.X, padx=10, pady=(2, 10))
                slot["l3_visible"] = True
        else:
            slot["l2"].configure(text="● Libre", font=T.ctk_font(10, "bold"), bg=bg_hex, fg=T.resolve(T.SUCCESS_TEXT))
            slot["l2"].pack_configure(pady=(2, 12))
            if slot["l3_visible"]:
                slot["l3"].pack_forget()
                slot["l3_visible"] = False

    def _actualizar_seleccion_tarjetas(self, prev_id, new_id):
        """Actualiza solo el borde de foco de las 2 tarjetas involucradas en < 1 ms."""
        for target_id in (prev_id, new_id):
            if target_id is None:
                continue
            slot = self._mesa_slot_by_id.get(target_id)
            if slot is not None and slot["visible"] and slot["mesa_data"] is not None:
                slot["sig"] = None
                self._pintar_slot_mesa(slot, slot["mesa_data"], slot["grid_pos"][0], slot["grid_pos"][1])

    def cargar_tarjetas_mesas(self):
        todas = database.obtener_mesas()
        ocupadas = [m for m in todas if m["estado"] == "Ocupada"]
        total_abierto = sum(m["subtotal"] + m["costo_domicilio"] for m in ocupadas)
        self.lbl_resumen_mesas.configure(text=f"Ocupadas: {len(ocupadas)}/{len(todas)}  •  En cuentas: {T.fmt_cop(total_abierto)}")

        mesas = [m for m in todas if self.filtro_tipo == "Todas" or m["tipo"] == self.filtro_tipo]
        self._mesa_slot_by_id = {}

        if not mesas:
            for slot in self._mesa_card_pool:
                if slot["visible"]:
                    slot["card"].grid_remove()
                    slot["visible"] = False
            if self._lbl_empty_mesas is None:
                self._lbl_empty_mesas = ctk.CTkLabel(
                    self.frame_cards, text="No hay cuentas en esta vista.",
                    font=T.font(11, "italic"), text_color=T.TEXT_MUTED
                )
            self._lbl_empty_mesas.grid(row=0, column=0, columnspan=3, pady=30)
            if hasattr(self.frame_cards, "_refrescar_scroll"):
                self.frame_cards.after_idle(self.frame_cards._refrescar_scroll)
            return

        if self._lbl_empty_mesas is not None:
            self._lbl_empty_mesas.grid_remove()

        while len(self._mesa_card_pool) < len(mesas):
            self._mesa_card_pool.append(self._crear_slot_mesa())

        for idx, m in enumerate(mesas):
            r = idx // 3
            c = idx % 3
            slot = self._mesa_card_pool[idx]
            self._pintar_slot_mesa(slot, m, r, c)
            self._mesa_slot_by_id[m["id"]] = slot

        for idx in range(len(mesas), len(self._mesa_card_pool)):
            slot = self._mesa_card_pool[idx]
            if slot["visible"]:
                slot["card"].grid_remove()
                slot["visible"] = False

        if hasattr(self.frame_cards, "_refrescar_scroll"):
            self.frame_cards.after_idle(self.frame_cards._refrescar_scroll)

    def seleccionar_mesa(self, mesa_id, refrescar_tarjetas=True):
        prev_id = self.mesa_seleccionada_id
        mesa = database.obtener_mesa_por_id(mesa_id)
        if not mesa:
            self.mesa_seleccionada_id = None
            self.mesa_actual = None
            self.lbl_mesa_titulo.configure(text="Selecciona una Mesa o Domicilio")
            self.lbl_mesa_sub.configure(text="")
            for it in self.tabla_items.get_children():
                self.tabla_items.delete(it)
            self.lbl_total_mesa.configure(text="Total: $0")
            self.cargar_tarjetas_mesas()
            return

        self.mesa_seleccionada_id = mesa_id
        self.mesa_actual = mesa
        self.items_mesa_actual = database.obtener_items_mesa(mesa_id)

        tiempo = self._tiempo_transcurrido(mesa["fecha_apertura"])
        tiempo_txt = f"  ·  {tiempo}" if tiempo and mesa["estado"] == "Ocupada" else ""
        self.lbl_mesa_titulo.configure(text=f"{mesa['nombre']}  ·  {mesa['estado'].upper()}{tiempo_txt}")

        info_partes = []
        if mesa["cliente_nombre"]:
            info_partes.append(f"Cliente: {mesa['cliente_nombre']}")
        if mesa["mesero"]:
            info_partes.append(f"Mesero: {mesa['mesero']}")
        if mesa["tipo"] == "Domicilio":
            if mesa["direccion"]:
                info_partes.append(f"Dir: {mesa['direccion']}")
            if mesa["domiciliario"]:
                info_partes.append(f"Domiciliario: {mesa['domiciliario']}")
            if mesa["costo_domicilio"] > 0:
                info_partes.append(f"Envío: {T.fmt_cop(mesa['costo_domicilio'])}")
        self.lbl_mesa_sub.configure(text="  •  ".join(info_partes) if info_partes else "Visualizando cuenta · Usa el buscador abajo para cargar nuevos productos.")

        for it in self.tabla_items.get_children():
            self.tabla_items.delete(it)

        subtotal = 0.0
        for item in self.items_mesa_actual:
            sub = item["precio"] * item["cantidad"]
            subtotal += sub
            cmd_txt = "OK" if item["impreso_comanda"] else "Nuevo"
            tag = "" if item["impreso_comanda"] else "nuevo"
            self.tabla_items.insert(
                "", tk.END,
                values=(item["item_id"], cmd_txt, item["nombre"], item["cantidad"], T.fmt_cop(item["precio"]), T.fmt_cop(sub), item["nota"]),
                tags=(tag,),
            )

        total_con_dom = subtotal + mesa["costo_domicilio"]
        self.lbl_total_mesa.configure(text=f"Total: {T.fmt_cop(total_con_dom)}")
        if refrescar_tarjetas or mesa_id not in self._mesa_slot_by_id:
            self.cargar_tarjetas_mesas()
        else:
            self._actualizar_seleccion_tarjetas(prev_id, mesa_id)

    def _crear_boton_rapido_mesa(self):
        slot = {"payload": None, "visible": False, "grid_pos": None, "sig": None}
        btn = ctk.CTkButton(
            self.frame_quick_mesa,
            text="",
            height=38, corner_radius=8, font=T.font(9, "bold"),
            fg_color=T.SURFACE_BG, hover_color=T.SELECTED_BG,
            text_color=T.TEXT_PRIMARY, border_color=T.BORDER_SUBTLE, border_width=1,
            command=lambda s=slot: self.agregar_producto_a_mesa(*s["payload"]) if s["payload"] else None,
        )
        slot["btn"] = btn
        return slot

    def actualizar_botones_rapidos_mesa(self, filtro=""):
        if filtro.strip():
            prods = database.obtener_productos(filtro.strip())[:12]
            lista = [(p[0], p[1] or "", p[2], p[5]) for p in prods]
        else:
            prods = database.obtener_productos_rapidos(limite=12)
            lista = [(p[0], p[1] or "", p[2], p[4]) for p in prods]

        if not lista:
            for slot in self._quick_btn_pool:
                if slot["visible"]:
                    slot["btn"].grid_remove()
                    slot["visible"] = False
            if self._lbl_empty_quick is None:
                self._lbl_empty_quick = ctk.CTkLabel(
                    self.frame_quick_mesa, text="Sin productos. Carga el catálogo en Inventario.",
                    font=T.font(10, "italic"), text_color=T.TEXT_MUTED
                )
            self._lbl_empty_quick.grid(row=0, column=0, columnspan=2, pady=15)
            return

        if self._lbl_empty_quick is not None:
            self._lbl_empty_quick.grid_remove()

        while len(self._quick_btn_pool) < len(lista):
            self._quick_btn_pool.append(self._crear_boton_rapido_mesa())

        for idx, (pid, cod, nom, precio) in enumerate(lista):
            r = idx // 2
            c = idx % 2
            slot = self._quick_btn_pool[idx]
            slot["payload"] = (pid, cod, nom, precio)
            if not slot["visible"] or slot["grid_pos"] != (r, c):
                slot["btn"].grid(row=r, column=c, padx=3, pady=2, sticky="ew")
                slot["visible"] = True
                slot["grid_pos"] = (r, c)
            sig = (pid, nom, precio)
            if slot["sig"] != sig:
                nom_corto = (nom[:21] + "…") if len(nom) > 22 else nom
                slot["btn"].configure(text=f"{nom_corto}\n{T.fmt_cop(precio)}")
                slot["sig"] = sig

        for idx in range(len(lista), len(self._quick_btn_pool)):
            slot = self._quick_btn_pool[idx]
            if slot["visible"]:
                slot["btn"].grid_remove()
                slot["visible"] = False

        if hasattr(self.frame_quick_mesa, "_refrescar_scroll"):
            self.frame_quick_mesa.after_idle(self.frame_quick_mesa._refrescar_scroll)

    def agregar_por_enter_mesa(self, _event=None):
        if self._busca_mesa_after_id is not None:
            try:
                self.app.root.after_cancel(self._busca_mesa_after_id)
            except Exception:
                pass
            self._busca_mesa_after_id = None
        q = self.entry_busca_mesa.get().strip()
        if not q:
            return
        prods = database.obtener_productos(q)
        if not prods:
            messagebox.showwarning("No encontrado", f"No se encontró producto para '{q}'.")
            return
        p = prods[0]
        self.agregar_producto_a_mesa(p[0], p[1] or "", p[2], p[5])
        self.entry_busca_mesa.delete(0, tk.END)
        self.actualizar_botones_rapidos_mesa("")

    def agregar_producto_a_mesa(self, pid, codigo, nombre, precio):
        if not self.mesa_seleccionada_id:
            messagebox.showwarning("Selecciona una cuenta", "Primero haz clic en una Mesa, Barra o Domicilio a la izquierda.")
            return
        try:
            cant = int(self.entry_cant_mesa.get() or 1)
            if cant <= 0:
                raise ValueError
        except ValueError:
            cant = 1
        nota = self.entry_nota_mesa.get().strip()

        if self.mesa_actual and self.mesa_actual["estado"] == "Libre":
            mesero = (self.app.current_user.get("nombre") or self.app.current_user.get("usuario")) if getattr(self.app, "current_user", None) else ""
            database.abrir_mesa(self.mesa_seleccionada_id, mesero=mesero)

        ok, msg = database.agregar_item_mesa(self.mesa_seleccionada_id, pid, codigo, nombre, precio, cant, nota)
        if not ok:
            messagebox.showwarning("Stock", msg)
            return

        self._notificar_cambio_stock_pos()
        self.entry_cant_mesa.delete(0, tk.END)
        self.entry_cant_mesa.insert(0, "1")
        self.entry_nota_mesa.delete(0, tk.END)
        self.seleccionar_mesa(self.mesa_seleccionada_id, refrescar_tarjetas=True)

    def ajustar_item_sel(self, delta):
        sel = self.tabla_items.selection()
        if not sel:
            messagebox.showwarning("Atención", "Selecciona un ítem de la cuenta.")
            return
        vals = self.tabla_items.item(sel[0])["values"]
        item_id = int(vals[0])
        comandado = (vals[1] == "OK")
        cant_actual = int(vals[3])
        nueva = cant_actual + delta

        if delta < 0 and comandado and hasattr(self.app, "es_admin") and not self.app.es_admin():
            ok_adm, _ = self.app.solicitar_autorizacion_admin(f"Reducir '{vals[2]}' (ya comandado) requiere autorización de Administrador.")
            if not ok_adm:
                return

        ok, msg = database.actualizar_cantidad_item_mesa(item_id, nueva)
        if not ok:
            messagebox.showwarning("Atención", msg)
        self.seleccionar_mesa(self.mesa_seleccionada_id)

    def quitar_item_sel(self):
        sel = self.tabla_items.selection()
        if not sel:
            messagebox.showwarning("Atención", "Selecciona un ítem para quitar.")
            return
        vals = self.tabla_items.item(sel[0])["values"]
        item_id = int(vals[0])
        comandado = (vals[1] == "OK")

        if comandado and hasattr(self.app, "es_admin") and not self.app.es_admin():
            ok_adm, _ = self.app.solicitar_autorizacion_admin(f"Eliminar '{vals[2]}' (ya comandado) requiere autorización de Administrador.")
            if not ok_adm:
                return

        database.eliminar_item_mesa(item_id)
        self.seleccionar_mesa(self.mesa_seleccionada_id)

    def enviar_comanda(self):
        if not self.mesa_actual:
            return
        pendientes = database.marcar_comanda_impresa(self.mesa_seleccionada_id)
        if not pendientes:
            messagebox.showinfo("Comanda al Día", "Todos los productos de esta cuenta ya fueron enviados a cocina/barra.")
            return

        usuario = (self.app.current_user.get("nombre") or self.app.current_user.get("usuario")) if getattr(self.app, "current_user", None) else ""
        texto_cmd = generar_texto_comanda(self.app.config, self.mesa_actual, pendientes, usuario)

        imp = (self.app.config or {}).get("impresora_ticket", "")
        if imp:
            from utils.printer import enviar_impresion_directa
            ok, msg = enviar_impresion_directa(imp, texto_cmd)
            if ok:
                messagebox.showinfo("Comanda Enviada", f"Comanda impresa ({len(pendientes)} línea(s) nuevas).")
            else:
                self._mostrar_preview_texto("Comanda Bar / Cocina", texto_cmd)
        else:
            self._mostrar_preview_texto("Comanda Bar / Cocina (Vista Previa)", texto_cmd)

        self.seleccionar_mesa(self.mesa_seleccionada_id)

    def emitir_precuenta(self):
        if not self.mesa_actual or not self.items_mesa_actual:
            messagebox.showwarning("Cuenta Vacía", "Agrega productos antes de emitir una pre-cuenta.")
            return
        prop_pct = float((self.app.config or {}).get("propina_porcentaje", 10.0))
        texto_pre = generar_texto_precuenta(self.app.config, self.mesa_actual, self.items_mesa_actual, prop_pct)
        self._mostrar_preview_texto(
            f"Pre-cuenta: {self.mesa_actual['nombre']}",
            texto_pre,
            telefono_wa=self.mesa_actual.get("cliente_telefono", ""),
        )

    def _mostrar_preview_texto(self, titulo, texto, telefono_wa=""):
        win = crear_dialogo(self.app.root, titulo, 400, 490)

        ctk.CTkLabel(win, text=titulo, font=T.font(13, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=12)
        txt = ctk.CTkTextbox(win, font=("Consolas", 10), fg_color=T.SURFACE_BG, text_color=T.TEXT_PRIMARY, border_color=T.BORDER_SUBTLE, border_width=1)
        txt.pack(fill=tk.BOTH, expand=True, padx=16, pady=6)
        txt.insert("1.0", texto)
        txt.configure(state="disabled")

        btns = ctk.CTkFrame(win, fg_color="transparent")
        btns.pack(fill=tk.X, padx=16, pady=12)

        def imprimir():
            imp = (self.app.config or {}).get("impresora_ticket", "")
            if not imp:
                messagebox.showwarning("Impresora", "Configura tu impresora térmica en Ajustes.", parent=win)
                return
            from utils.printer import enviar_impresion_directa
            ok, m = enviar_impresion_directa(imp, texto)
            if ok:
                messagebox.showinfo("Impreso", m, parent=win)
                win._cerrar_seguro()
            else:
                messagebox.showerror("Error", m, parent=win)

        def enviar_wa():
            tel = telefono_wa or simpledialog.askstring("WhatsApp", "Número de WhatsApp (ej: 3001234567):", parent=win)
            if tel:
                abrir_whatsapp(tel, texto)

        ctk.CTkButton(btns, text="Imprimir", height=38, corner_radius=T.RADIUS_CONTROL, fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, font=T.font(11, "bold"), command=imprimir).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        ctk.CTkButton(btns, text="WhatsApp", height=38, corner_radius=T.RADIUS_CONTROL, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=enviar_wa).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(4, 0))

    def modal_nueva_mesa(self):
        win = crear_dialogo(self.app.root, "Agregar Mesa o Barra", width=360, height=260)

        ctk.CTkLabel(win, text="NUEVO ESPACIO", font=T.font(13, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=14)
        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill=tk.X, padx=22)

        ctk.CTkLabel(body, text="Nombre (ej: Mesa 9, VIP 1, Terraza 2):", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W)
        ent_nom = ctk.CTkEntry(body, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY, font=T.font(11))
        ent_nom.pack(fill=tk.X, pady=(2, 10))
        ent_nom.focus_set()

        ctk.CTkLabel(body, text="Tipo:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W)
        combo_t = ctk.CTkComboBox(
            body, values=["Mesa", "Barra"], height=34, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            button_color=T.SURFACE_SUBTLE, button_hover_color=T.NEUTRAL_HOVER,
            dropdown_fg_color=T.SURFACE_BG, dropdown_text_color=T.TEXT_PRIMARY, dropdown_hover_color=T.SELECTED_BG,
            font=T.font(11),
        )
        combo_t.pack(fill=tk.X, pady=(2, 14))
        combo_t.set("Mesa")

        def crear():
            nom = ent_nom.get().strip()
            if not nom:
                return
            ok, msg, mid = database.crear_mesa(nom, combo_t.get())
            if ok:
                win.destroy()
                self.seleccionar_mesa(mid)
            else:
                messagebox.showerror("Error", msg, parent=win)

        ent_nom.bind("<Return>", lambda _e: crear())
        ctk.CTkButton(body, text="Crear", fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"), command=crear).pack(fill=tk.X)

    def modal_nuevo_domicilio(self):
        win = crear_dialogo(self.app.root, "Nuevo Pedido a Domicilio", width=430, height=480)

        hdr = ctk.CTkFrame(win, fg_color=BRAND_DARK, corner_radius=0, height=52)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        ctk.CTkLabel(hdr, text="NUEVO DOMICILIO", font=T.font(12, "bold"), text_color=BRAND_GOLD_LIGHT).pack(pady=14)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill=tk.BOTH, expand=True, padx=22, pady=12)

        campos = [
            ("Nombre del Cliente *:", "cliente", "Ej: Carlos Pérez"),
            ("Teléfono / WhatsApp:", "tel", "Ej: 3001234567"),
            ("Dirección de Entrega *:", "dir", "Ej: Cra 15 # 42-10 Apto 301"),
            ("Domiciliario asignado:", "dom", "Ej: Andrés (Moto)"),
            ("Valor del Domicilio ($):", "costo", "5000"),
            ("Notas:", "notas", "Ej: Llevar vueltas de $50.000"),
        ]
        ents = {}
        for lbl, key, ph in campos:
            ctk.CTkLabel(body, text=lbl, font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, pady=(4, 1))
            e = ctk.CTkEntry(body, height=32, corner_radius=T.RADIUS_CONTROL, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY, placeholder_text=ph, placeholder_text_color=T.TEXT_MUTED, font=T.font(10))
            e.pack(fill=tk.X)
            if key == "costo":
                e.insert(0, "5000")
            ents[key] = e
        ents["cliente"].focus_set()

        def crear_dom():
            cli = ents["cliente"].get().strip()
            dire = ents["dir"].get().strip()
            if not cli or not dire:
                messagebox.showwarning("Faltan datos", "Nombre del cliente y dirección son obligatorios.", parent=win)
                return
            try:
                costo_d = float((ents["costo"].get() or "0").replace(",", ""))
            except ValueError:
                costo_d = 0.0
            ok, _etiq, mid = database.crear_domicilio(cli, ents["tel"].get(), dire, ents["dom"].get(), costo_d, ents["notas"].get())
            if ok:
                win.destroy()
                self.cambiar_filtro("Domicilio")
                self.seleccionar_mesa(mid)

        ctk.CTkButton(body, text="Crear Cuenta de Domicilio", height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(11, "bold"), command=crear_dom).pack(fill=tk.X, pady=(14, 0))

    def modal_editar_datos_mesa(self):
        if not self.mesa_actual:
            messagebox.showwarning("Atención", "Selecciona una mesa primero.")
            return
        m = self.mesa_actual
        win = crear_dialogo(self.app.root, f"Datos de {m['nombre']}", width=410, height=440)

        ctk.CTkLabel(win, text=f"DATOS DE {m['nombre'].upper()}", font=T.font(12, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=12)
        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill=tk.BOTH, expand=True, padx=22)

        campos = [
            ("Nombre del Cliente:", "cliente_nombre", m["cliente_nombre"]),
            ("Mesero / Atiende:", "mesero", m["mesero"]),
            ("Teléfono / WhatsApp:", "cliente_telefono", m["cliente_telefono"]),
            ("Dirección (Domicilio):", "direccion", m["direccion"]),
            ("Domiciliario:", "domiciliario", m["domiciliario"]),
            ("Costo Domicilio ($):", "costo_domicilio", f"{m['costo_domicilio']:.0f}"),
        ]
        ents = {}
        for lbl, key, val in campos:
            ctk.CTkLabel(body, text=lbl, font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, pady=(4, 1))
            e = ctk.CTkEntry(body, height=32, corner_radius=T.RADIUS_CONTROL, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY, font=T.font(10))
            e.pack(fill=tk.X)
            if val:
                e.insert(0, val)
            ents[key] = e

        def guardar():
            try:
                cdom = float((ents["costo_domicilio"].get() or "0").replace(",", ""))
            except ValueError:
                cdom = 0.0
            database.abrir_mesa(
                m["id"],
                cliente_nombre=ents["cliente_nombre"].get(),
                mesero=ents["mesero"].get(),
                cliente_telefono=ents["cliente_telefono"].get(),
                direccion=ents["direccion"].get(),
                domiciliario=ents["domiciliario"].get(),
                costo_domicilio=cdom,
            )
            win.destroy()
            self.seleccionar_mesa(m["id"])

        ctk.CTkButton(body, text="Guardar Datos", height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(11, "bold"), command=guardar).pack(fill=tk.X, pady=14)

    def modal_mover_unir(self):
        if not self.mesa_actual or self.mesa_actual["estado"] != "Ocupada":
            messagebox.showwarning("Atención", "Selecciona una mesa ocupada para mover o unir.")
            return
        otras = [m for m in database.obtener_mesas() if m["id"] != self.mesa_actual["id"] and m["tipo"] != "Domicilio"]
        if not otras:
            return

        win = crear_dialogo(self.app.root, "Mover o Unir Cuenta", width=370, height=230)

        ctk.CTkLabel(win, text=f"Mover / Unir {self.mesa_actual['nombre']} hacia:", font=T.font(12, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=16)
        opciones = [f"{m['id']} - {m['nombre']} ({m['estado']})" for m in otras]
        combo = ctk.CTkComboBox(
            win, values=opciones, width=290, height=36, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            button_color=T.SURFACE_SUBTLE, button_hover_color=T.NEUTRAL_HOVER,
            dropdown_fg_color=T.SURFACE_BG, dropdown_text_color=T.TEXT_PRIMARY, dropdown_hover_color=T.SELECTED_BG,
            font=T.font(11),
        )
        combo.pack(pady=8)
        combo.set(opciones[0])

        def confirmar():
            dest_id = int(combo.get().split(" - ")[0])
            ok, msg = database.mover_o_unir_mesa(self.mesa_actual["id"], dest_id)
            if ok:
                messagebox.showinfo("Listo", msg, parent=win)
                win.destroy()
                self.seleccionar_mesa(dest_id)
            else:
                messagebox.showerror("Error", msg, parent=win)

        ctk.CTkButton(win, text="Confirmar Traslado / Unión", fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"), command=confirmar).pack(pady=16, padx=22, fill=tk.X)

    def modal_dividir_cuenta(self):
        if not self.mesa_actual or not self.items_mesa_actual:
            messagebox.showwarning("Cuenta Vacía", "No hay ítems para dividir.")
            return

        win = crear_dialogo(self.app.root, f"Dividir Cuenta - {self.mesa_actual['nombre']}", width=490, height=520)

        total_mesa = self.mesa_actual["subtotal"] + self.mesa_actual["costo_domicilio"]
        ctk.CTkLabel(win, text=f"DIVIDIR CUENTA: {self.mesa_actual['nombre'].upper()}", font=T.font(12, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=(14, 4))
        ctk.CTkLabel(win, text=f"Total actual de la cuenta: {T.fmt_cop(total_mesa)}", font=T.font(11, "bold"), text_color=T.TEXT_SECONDARY).pack(pady=(0, 8))

        # Opción 1: Partes iguales
        f_eq = ctk.CTkFrame(win, fg_color=T.SURFACE_BG, corner_radius=T.RADIUS_CONTROL, border_color=T.BORDER_SUBTLE, border_width=1)
        f_eq.pack(fill=tk.X, padx=18, pady=6)
        ctk.CTkLabel(f_eq, text="1. Calculadora en partes iguales:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, padx=12, pady=(8, 4))
        row_eq = ctk.CTkFrame(f_eq, fg_color="transparent")
        row_eq.pack(fill=tk.X, padx=12, pady=(0, 10))
        ctk.CTkLabel(row_eq, text="Personas:", font=T.font(10), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)
        ent_pers = ctk.CTkEntry(row_eq, width=58, height=30, justify="center", fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"))
        ent_pers.insert(0, "2")
        ent_pers.pack(side=tk.LEFT, padx=8)
        lbl_por_pers = ctk.CTkLabel(row_eq, text=f"Cada uno: {T.fmt_cop(total_mesa / 2)}", font=T.font(11, "bold"), text_color=T.TEXT_PRIMARY)
        lbl_por_pers.pack(side=tk.RIGHT)

        def calc_pers(_e=None):
            try:
                n = max(1, int(ent_pers.get() or 1))
                lbl_por_pers.configure(text=f"Cada uno: {T.fmt_cop(total_mesa / n)}")
            except ValueError:
                pass
        ent_pers.bind("<KeyRelease>", calc_pers)

        # Opción 2: Cobro parcial por ítems (el cliente que se va paga solo lo suyo)
        ctk.CTkLabel(win, text="2. O selecciona productos para cobrar ahora (cobro parcial):", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, padx=18, pady=(10, 4))

        scroll_it = ctk.CTkScrollableFrame(win, height=210, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_CONTROL)
        mejorar_scroll_frame(scroll_it, ancho=7)
        scroll_it.pack(fill=tk.BOTH, expand=True, padx=18, pady=4)

        controles_parcial = []
        lbl_sub_parcial = ctk.CTkLabel(win, text="Total parcial seleccionado: $0", font=T.font(12, "bold"), text_color=T.TEXT_PRIMARY)

        def recalc_parcial(*_a):
            tot_p = 0.0
            for item, ent_q in controles_parcial:
                try:
                    q = max(0, min(item["cantidad"], int(ent_q.get() or 0)))
                except ValueError:
                    q = 0
                tot_p += q * item["precio"]
            lbl_sub_parcial.configure(text=f"Total parcial seleccionado: {T.fmt_cop(tot_p)}")

        for item in self.items_mesa_actual:
            f_i = ctk.CTkFrame(scroll_it, fg_color="transparent")
            f_i.pack(fill=tk.X, pady=3)
            ctk.CTkLabel(f_i, text=f"{item['nombre']} (x{item['cantidad']} @ {T.fmt_cop(item['precio'])})", font=T.font(10), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)
            ctk.CTkLabel(f_i, text="Cobrar:", font=T.font(9), text_color=T.TEXT_MUTED).pack(side=tk.RIGHT, padx=(4, 2))
            eq = ctk.CTkEntry(f_i, width=52, height=28, justify="center", fg_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY, font=T.font(10))
            eq.insert(0, "0")
            eq.pack(side=tk.RIGHT)
            eq.bind("<KeyRelease>", recalc_parcial)
            controles_parcial.append((item, eq))

        lbl_sub_parcial.pack(pady=6)

        def cobrar_parcial():
            items_cobrar = []
            ajustes = []
            for item, ent_q in controles_parcial:
                try:
                    q = int(ent_q.get() or 0)
                except ValueError:
                    q = 0
                if q > 0:
                    q_real = min(q, item["cantidad"])
                    copia = dict(item)
                    copia["cantidad"] = q_real
                    items_cobrar.append(copia)
                    ajustes.append((item["item_id"], item["cantidad"] - q_real))
            if not items_cobrar:
                messagebox.showwarning("Atención", "Indica al menos 1 producto con cantidad mayor a 0.", parent=win)
                return

            win.destroy()
            exito, _res = mostrar_modal_cobro(
                self.app,
                items=items_cobrar,
                cliente_nombre=self.mesa_actual.get("cliente_nombre", ""),
                cliente_telefono=self.mesa_actual.get("cliente_telefono", ""),
                mesa_nombre=f"{self.mesa_actual['nombre']} (Parcial)",
                tipo_servicio=self.mesa_actual["tipo"],
            )
            if exito:
                for iid, restante in ajustes:
                    database.actualizar_cantidad_item_mesa(iid, restante)
                # Si ya no quedan ítems en la mesa, liberarla automáticamente
                if not database.obtener_items_mesa(self.mesa_seleccionada_id):
                    database.liberar_mesa(self.mesa_seleccionada_id)
                    self.mesa_seleccionada_id = None
                self.refrescar_todo()

        ctk.CTkButton(win, text="Cobrar Ítems Seleccionados", height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(11, "bold"), command=cobrar_parcial).pack(fill=tk.X, padx=18, pady=(4, 14))

    def cobrar_mesa_completa(self):
        if not self.mesa_actual or not self.items_mesa_actual:
            messagebox.showwarning("Cuenta Vacía", "Esta cuenta no tiene productos para cobrar.")
            return
        m = self.mesa_actual
        prop_pct = float((self.app.config or {}).get("propina_porcentaje", 10.0))
        prop_sug = round(m["subtotal"] * (prop_pct / 100.0)) if (m["tipo"] != "Domicilio" and prop_pct > 0) else 0.0

        exito, _res = mostrar_modal_cobro(
            self.app,
            items=self.items_mesa_actual,
            propina_inicial=prop_sug,
            valor_domicilio=m["costo_domicilio"],
            cliente_nombre=m["cliente_nombre"],
            cliente_telefono=m["cliente_telefono"],
            mesa_nombre=m["nombre"],
            tipo_servicio=m["tipo"],
            domiciliario=m["domiciliario"],
            direccion_domicilio=m["direccion"],
        )
        if exito:
            database.liberar_mesa(m["id"])
            self.mesa_seleccionada_id = None
            self.refrescar_todo()

    def cancelar_liberar_mesa(self):
        if not self.mesa_actual:
            return
        tiene_comandados = any(it["impreso_comanda"] == 1 for it in self.items_mesa_actual)
        if tiene_comandados and hasattr(self.app, "es_admin") and not self.app.es_admin():
            ok_adm, _ = self.app.solicitar_autorizacion_admin(f"Cancelar '{self.mesa_actual['nombre']}' con productos ya comandados requiere autorización de Administrador.")
            if not ok_adm:
                return
        if messagebox.askyesno("Liberar Cuenta", f"¿Seguro que deseas vaciar y liberar '{self.mesa_actual['nombre']}' sin cobrar?"):
            database.liberar_mesa(self.mesa_actual["id"])
            self.mesa_seleccionada_id = None
            self.refrescar_todo()
