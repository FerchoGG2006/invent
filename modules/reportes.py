"""
Módulo de Historial de Ventas y Analíticas adaptado a Estanco / Resto-bar con tokens.json:
- Desglose real de medios de pago Colombia (Efectivo, Nequi, Daviplata, Transferencia, Datáfono, Fiado)
- Reimpresión de tickets completos y Corte de caja rápido con WhatsApp
- Filtros persistentes al volver del detalle y cifras alineadas a la derecha (T.fmt_cop)
- Analíticas con período y unidad visibles, valores exactos, series distinguibles por etiquetas,
  trazos y patrones (no solo color), diferenciando claramente 'Sin datos' de '$0'
- Adaptación completa a Modo Día y Modo Noche (incluyendo calendario y gráficos Matplotlib)
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import customtkinter as ctk
import database
import csv
import datetime
import calendar

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from utils.tickets import generar_texto_ticket, abrir_whatsapp
from utils import theme as T
from utils.ui_components import crear_dialogo


class CalendarDialog(ctk.CTkToplevel):
    def __init__(self, parent, callback, cancel_callback):
        super().__init__(parent)
        self.title("Seleccionar Fecha")
        self.configure(fg_color=T.CANVAS_BG)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        width, height = 400, 430
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

        self.callback = callback
        self.cancel_callback = cancel_callback
        self.hoy = datetime.datetime.now()
        self.year = self.hoy.year
        self.month = self.hoy.month

        self.protocol("WM_DELETE_WINDOW", self.cancelar)
        self.bind("<Escape>", lambda _e: self.cancelar())
        self.crear_interfaz()
        self.dibujar_calendario()

    def crear_interfaz(self):
        self.frame_header = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_header.pack(fill=tk.X, padx=20, pady=(20, 10))

        ctk.CTkButton(
            self.frame_header, text="◀", width=38, height=38,
            fg_color=T.NEUTRAL_BG, text_color=T.TEXT_PRIMARY,
            hover_color=T.NEUTRAL_HOVER, corner_radius=8,
            font=T.font(11, "bold"), command=self.mes_anterior
        ).pack(side=tk.LEFT)

        self.lbl_mes_anio = ctk.CTkLabel(self.frame_header, text="", font=T.font(13, "bold"), text_color=T.TEXT_PRIMARY)
        self.lbl_mes_anio.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ctk.CTkButton(
            self.frame_header, text="▶", width=38, height=38,
            fg_color=T.NEUTRAL_BG, text_color=T.TEXT_PRIMARY,
            hover_color=T.NEUTRAL_HOVER, corner_radius=8,
            font=T.font(11, "bold"), command=self.mes_siguiente
        ).pack(side=tk.RIGHT)

        self.frame_cuerpo = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_cuerpo.pack(fill=tk.BOTH, expand=True, padx=20, pady=(5, 20))

        for i in range(7):
            self.frame_cuerpo.grid_columnconfigure(i, weight=1, uniform="calendar_cols")

        for i, dia in enumerate(["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]):
            color = T.DANGER_TEXT if i in (5, 6) else T.TEXT_SECONDARY
            ctk.CTkLabel(self.frame_cuerpo, text=dia, font=T.font(10, "bold"), text_color=color).grid(row=0, column=i, pady=(0, 10), sticky="nsew")

        self.day_widgets = []

    def dibujar_calendario(self):
        for w in self.day_widgets:
            w.destroy()
        self.day_widgets.clear()

        meses = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
        self.lbl_mes_anio.configure(text=f"{meses[self.month - 1]} {self.year}")

        for r_idx, week in enumerate(calendar.monthcalendar(self.year, self.month)):
            self.frame_cuerpo.grid_rowconfigure(r_idx + 1, weight=1, uniform="rows")
            for c_idx, day in enumerate(week):
                if day == 0:
                    continue
                es_hoy = (self.year == self.hoy.year and self.month == self.hoy.month and day == self.hoy.day)
                fg = T.PRIMARY_BG if es_hoy else T.SURFACE_BG
                hover = T.PRIMARY_HOVER if es_hoy else T.SELECTED_BG
                tcol = T.PRIMARY_TEXT if es_hoy else T.TEXT_PRIMARY
                btn = ctk.CTkButton(
                    self.frame_cuerpo, text=str(day), width=42, height=42,
                    fg_color=fg, text_color=tcol, hover_color=hover,
                    corner_radius=8, font=T.font(10, "bold"),
                    border_color=T.AMBER if es_hoy else T.BORDER_SUBTLE, border_width=1,
                    command=lambda d=day: self.seleccionar_dia(d)
                )
                btn.grid(row=r_idx + 1, column=c_idx, padx=3, pady=3)
                self.day_widgets.append(btn)

    def mes_anterior(self):
        self.month -= 1
        if self.month < 1:
            self.month = 12
            self.year -= 1
        self.dibujar_calendario()

    def mes_siguiente(self):
        self.month += 1
        if self.month > 12:
            self.month = 1
            self.year += 1
        self.dibujar_calendario()

    def seleccionar_dia(self, dia):
        self.callback(datetime.date(self.year, self.month, dia))
        self.destroy()

    def cancelar(self):
        self.cancel_callback()
        self.destroy()


class ReportesTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_reportes
        self.tab_analiticas = app.tab_analiticas
        self.ventas_data = []

        self.construir_tab()
        self.construir_tab_analiticas()

    def _es_admin(self):
        return self.app.es_admin() if hasattr(self.app, "es_admin") else True

    def construir_tab(self):
        hdr_hist = ctk.CTkFrame(self.tab, fg_color="transparent")
        hdr_hist.pack(fill=tk.X, padx=20, pady=(16, 4))
        ctk.CTkLabel(hdr_hist, text="Historial de ventas", font=T.font(22, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        self.btn_corte = ctk.CTkButton(hdr_hist, text="Corte Hoy", font=T.font(10, "bold"), fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=34, width=90, corner_radius=8, command=self.generar_corte_caja)
        self.btn_corte.pack(side=tk.RIGHT, padx=(4, 0))

        self.btn_backup = ctk.CTkButton(hdr_hist, text="Respaldo", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=34, width=82, corner_radius=8, command=self.app.respaldar_base_datos)
        self.btn_backup.pack(side=tk.RIGHT, padx=4)

        self.btn_exportar_pdf = ctk.CTkButton(hdr_hist, text="PDF", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=34, width=58, corner_radius=8, command=self.exportar_reporte_pdf)
        self.btn_exportar_pdf.pack(side=tk.RIGHT, padx=4)

        self.btn_exportar = ctk.CTkButton(hdr_hist, text="CSV", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=34, width=58, corner_radius=8, command=self.exportar_reporte_csv)
        self.btn_exportar.pack(side=tk.RIGHT, padx=4)

        self.frame_cards = ctk.CTkFrame(self.tab, fg_color="transparent")
        self.frame_cards.pack(fill=tk.X, padx=20, pady=(6, 4))

        # Tarjeta 1: Ventas Totales
        self.card_hoy = ctk.CTkFrame(self.frame_cards, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
        self.card_hoy.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        ctk.CTkLabel(self.card_hoy, text="Ventas del Período", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, padx=14, pady=(10, 0))
        self.lbl_card_hoy_valor = ctk.CTkLabel(self.card_hoy, text="$0", font=T.font(18, "bold"), text_color=T.TEXT_PRIMARY)
        self.lbl_card_hoy_valor.pack(anchor=tk.W, padx=14, pady=(2, 0))
        self.lbl_card_hoy_sub = ctk.CTkLabel(self.card_hoy, text="0 transacciones", font=T.font(10), text_color=T.TEXT_MUTED)
        self.lbl_card_hoy_sub.pack(anchor=tk.W, padx=14, pady=(0, 10))

        # Tarjeta 2: Medios de Pago Colombia
        self.card_total = ctk.CTkFrame(self.frame_cards, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
        self.card_total.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6)
        ctk.CTkLabel(self.card_total, text="Medios de Pago", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, padx=14, pady=(10, 0))
        self.lbl_card_tot_sub = ctk.CTkLabel(
            self.card_total, text="Efe: $0 | Nequi: $0\nDavi: $0 | Datáf: $0",
            font=T.font(10, "bold"), text_color=T.TEXT_PRIMARY, justify=tk.LEFT
        )
        self.lbl_card_tot_sub.pack(anchor=tk.W, padx=14, pady=(2, 10))

        # Tarjeta 3: Utilidad (se oculta a cajeros)
        self.card_utilidad = ctk.CTkFrame(self.frame_cards, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
        self.card_utilidad.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6)
        ctk.CTkLabel(self.card_utilidad, text="Ganancia Neta (Utilidad)", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, padx=14, pady=(10, 0))
        self.lbl_card_ut_valor = ctk.CTkLabel(self.card_utilidad, text="$0", font=T.font(18, "bold"), text_color=T.SUCCESS_TEXT)
        self.lbl_card_ut_valor.pack(anchor=tk.W, padx=14, pady=(2, 0))
        self.lbl_card_ut_sub = ctk.CTkLabel(self.card_utilidad, text="Propinas: $0", font=T.font(10), text_color=T.TEXT_MUTED)
        self.lbl_card_ut_sub.pack(anchor=tk.W, padx=14, pady=(0, 10))

        # Tarjeta 4: Top 3
        self.card_top = ctk.CTkFrame(self.frame_cards, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
        self.card_top.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))
        ctk.CTkLabel(self.card_top, text="Top 3 Más Vendidos", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, padx=14, pady=(10, 0))
        self.lbl_card_top_valor = ctk.CTkLabel(self.card_top, text="Sin ventas en el período", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY, justify=tk.LEFT)
        self.lbl_card_top_valor.pack(anchor=tk.W, padx=14, pady=(2, 10))

        # Grid de Reportes
        frame_reporte_grid = ctk.CTkFrame(self.tab, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
        frame_reporte_grid.pack(fill=tk.BOTH, expand=True, padx=20, pady=(10, 16))

        frame_controles_rep = ctk.CTkFrame(frame_reporte_grid, fg_color="transparent")
        frame_controles_rep.pack(fill=tk.X, padx=16, pady=12)

        ctk.CTkLabel(frame_controles_rep, text="Período:", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(side=tk.LEFT, padx=(0, 6))
        self.combo_filtro_fecha = ctk.CTkComboBox(
            frame_controles_rep, values=["Hoy", "Últimos 7 días", "Este Mes", "Todo", "Elegir Día..."],
            font=T.font(10), height=34, width=148, command=self._on_filtro_changed,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY
        )
        self.combo_filtro_fecha.pack(side=tk.LEFT, padx=(0, 8))
        self.combo_filtro_fecha.set("Hoy")
        self._filtro_fecha_especifica = None

        self.btn_config = ctk.CTkButton(frame_controles_rep, text="Ajustes", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=34, width=76, corner_radius=8, command=self.app.mostrar_editar_configuracion)
        self.btn_config.pack(side=tk.RIGHT, padx=(4, 0))

        self.btn_usuarios = ctk.CTkButton(frame_controles_rep, text="Usuarios", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=34, width=82, corner_radius=8, command=self.app.mostrar_gestion_usuarios)
        self.btn_usuarios.pack(side=tk.RIGHT, padx=4)

        self.btn_anular = ctk.CTkButton(frame_controles_rep, text="Anular", font=T.font(10, "bold"), fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT, height=34, width=72, corner_radius=8, command=self.anular_venta_seleccionada)
        self.btn_anular.pack(side=tk.RIGHT, padx=4)

        self.btn_devolucion = ctk.CTkButton(frame_controles_rep, text="Devolución", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=34, width=92, corner_radius=8, command=self.devolver_venta_parcial)
        self.btn_devolucion.pack(side=tk.RIGHT, padx=4)

        self.btn_reimprimir = ctk.CTkButton(frame_controles_rep, text="Comprobante", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=34, width=102, corner_radius=8, command=self.reimprimir_ticket_seleccionado)
        self.btn_reimprimir.pack(side=tk.RIGHT, padx=4)

        frame_tabla = ctk.CTkFrame(frame_reporte_grid, fg_color="transparent")
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 16))

        columnas_rep = ("id", "cuenta", "nombre", "cantidad", "precio", "descuento", "total", "fecha", "metodo_pago")
        self.tabla_reporte = ttk.Treeview(frame_tabla, columns=columnas_rep, show="headings")

        headers_rep = [
            ("Ref / ID", 58), ("Cuenta", 95), ("Producto", 185), ("Cant.", 52),
            ("Unit.", 86), ("Desc.", 74), ("Total", 94), ("Fecha / Hora", 142), ("Pago", 96)
        ]
        for col, (texto, ancho) in zip(columnas_rep, headers_rep):
            self.tabla_reporte.heading(col, text=texto)
            anc = tk.E if col in ("cantidad", "precio", "descuento", "total") else (tk.W if col in ("nombre", "cuenta") else tk.CENTER)
            self.tabla_reporte.column(col, width=ancho, minwidth=46, anchor=anc)

        scroll_y = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=self.tabla_reporte.yview)
        scroll_x = ttk.Scrollbar(frame_tabla, orient=tk.HORIZONTAL, command=self.tabla_reporte.xview)
        self.tabla_reporte.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.tabla_reporte.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)

    def aplicar_permisos_rol(self):
        es_admin = self._es_admin()
        if es_admin:
            if not self.card_utilidad.winfo_ismapped():
                self.card_utilidad.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6, before=self.card_top)
        else:
            self.card_utilidad.pack_forget()

        st = tk.NORMAL if es_admin else tk.DISABLED
        for b in (self.btn_config, self.btn_usuarios, self.btn_backup, self.btn_exportar, self.btn_exportar_pdf):
            b.configure(state=st)

    def _on_filtro_changed(self, seleccion):
        if seleccion == "Elegir Día...":
            self._abrir_selector_fecha()
        else:
            self._filtro_fecha_especifica = None
            self.reporte_actualizar_datos()

    def _abrir_selector_fecha(self):
        def callback(fecha):
            self._filtro_fecha_especifica = fecha.strftime("%Y-%m-%d")
            self.combo_filtro_fecha.set(fecha.strftime("%d/%m/%Y"))
            self.reporte_actualizar_datos()

        def cancelar():
            self.combo_filtro_fecha.set("Hoy")
            self._filtro_fecha_especifica = None
            self.reporte_actualizar_datos()

        CalendarDialog(self.app.root, callback, cancelar)

    def reporte_actualizar_datos(self):
        filtro = self.combo_filtro_fecha.get()
        fecha_especifica = self._filtro_fecha_especifica
        resumen = database.obtener_resumen_ventas(filtro, fecha_especifica=fecha_especifica)

        self.lbl_card_hoy_valor.configure(text=T.fmt_cop(resumen['total']))
        self.lbl_card_hoy_sub.configure(text=f"{resumen['cant']} ítems vendidos")

        self.lbl_card_tot_sub.configure(
            text=f"Efe: {T.fmt_cop(resumen['efe'])} | Nequi: {T.fmt_cop(resumen['nequi'])}\n"
                 f"Davi: {T.fmt_cop(resumen['daviplata'])} | Datáf/Tr: {T.fmt_cop(resumen['datafono'] + resumen['transferencia'])}"
        )

        self.lbl_card_ut_valor.configure(
            text=T.fmt_cop(resumen['utilidad']),
            text_color=T.SUCCESS_TEXT if resumen['utilidad'] >= 0 else T.DANGER_TEXT
        )
        self.lbl_card_ut_sub.configure(text=f"Propinas: {T.fmt_cop(resumen['propinas'])}  •  Fiado: {T.fmt_cop(resumen['fiado'])}")

        top_prods = database.obtener_top_productos(filtro, fecha_especifica=fecha_especifica)
        if top_prods:
            self.lbl_card_top_valor.configure(text="\n".join([f"{i+1}. {p[0][:20]} ({p[1]})" for i, p in enumerate(top_prods)]))
        else:
            self.lbl_card_top_valor.configure(text="Sin ventas en el período")

        for item in self.tabla_reporte.get_children():
            self.tabla_reporte.delete(item)

        self.ventas_data = database.obtener_ventas_reporte(filtro, fecha_especifica=fecha_especifica)
        for v in self.ventas_data:
            cuenta = v[17] if len(v) > 17 and v[17] else "Mostrador"
            self.tabla_reporte.insert("", tk.END, values=(
                v[0], cuenta, v[2], v[3], T.fmt_cop(v[4]),
                T.fmt_cop(v[8]) if v[8] else "$0", T.fmt_cop(v[5]), str(v[6])[:16], v[7]
            ))

    def reimprimir_ticket_seleccionado(self):
        seleccion = self.tabla_reporte.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona una transacción para ver/imprimir su comprobante.")
            return

        venta_id = int(self.tabla_reporte.item(seleccion[0])["values"][0])
        venta = next((v for v in self.ventas_data if v[0] == venta_id), None)
        if not venta:
            return

        ticket_grupo = venta[18] if len(venta) > 18 else ""
        grupo_ventas = database.obtener_ventas_por_ticket(ticket_grupo) if ticket_grupo else [venta]

        items = [{"nombre": r[2], "cantidad": r[3], "precio": r[4], "nota": ""} for r in grupo_ventas]
        descuento_tot = sum(float(r[8] or 0) for r in grupo_ventas)
        propina_tot = sum(float(r[16] or 0) for r in grupo_ventas if len(r) > 16)
        iva_tot = sum(float(r[11] or 0) for r in grupo_ventas)
        dom_tot = sum(float(r[20] or 0) for r in grupo_ventas if len(r) > 20)
        recibido = float(grupo_ventas[0][18]) if len(grupo_ventas[0]) > 18 else 0.0
        cambio = float(grupo_ventas[0][19]) if len(grupo_ventas[0]) > 19 else 0.0
        mesa_nom = grupo_ventas[0][17] if len(grupo_ventas[0]) > 17 else ""
        pagos_mix = database.obtener_pagos_mixtos_venta([r[0] for r in grupo_ventas]) if venta[7] == "Mixto" else []

        texto_ticket = generar_texto_ticket(
            config=self.app.config,
            items=items,
            metodo_pago=venta[7],
            descuento=descuento_tot,
            propina=propina_tot,
            valor_domicilio=dom_tot,
            iva_calculado=iva_tot,
            pagos_mixtos=pagos_mix,
            monto_recibido=recibido,
            cambio=cambio,
            cliente_nombre=venta[9] or "",
            cliente_identificacion=venta[10] or "",
            mesa_nombre=mesa_nom,
            ticket_id=ticket_grupo or str(venta[0]),
            es_copia=True,
            es_cortesia=bool(venta[14]),
            autorizado_por=venta[15] or "",
            fecha_str=str(venta[6])[:16],
        )

        win = crear_dialogo(self.app.root, f"Copia de Comprobante #{ticket_grupo or venta_id}", 400, 540)

        ctk.CTkLabel(win, text="Copia de Comprobante", font=T.font(13, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=12)
        txt = ctk.CTkTextbox(win, font=("Consolas", 10), fg_color=T.SURFACE_BG, text_color=T.TEXT_PRIMARY, border_color=T.BORDER_SUBTLE, border_width=1)
        txt.pack(pady=4, padx=16, fill=tk.BOTH, expand=True)
        txt.insert(tk.END, texto_ticket)
        txt.configure(state="disabled")

        def imprimir():
            impresora = (self.app.config or {}).get("impresora_ticket", "")
            if not impresora:
                messagebox.showerror("Error", "No hay impresora configurada en Ajustes.", parent=win)
                return
            from utils.printer import enviar_impresion_directa
            exito, msg = enviar_impresion_directa(impresora, texto_ticket)
            if exito:
                messagebox.showinfo("Éxito", msg, parent=win)
            else:
                messagebox.showerror("Error de Impresión", msg, parent=win)

        def enviar_wa():
            tel = simpledialog.askstring("WhatsApp", "Número de WhatsApp (ej: 3001234567):", parent=win)
            if tel:
                abrir_whatsapp(tel, texto_ticket)

        btns = ctk.CTkFrame(win, fg_color="transparent")
        btns.pack(fill=tk.X, padx=16, pady=12)
        ctk.CTkButton(btns, text="Imprimir", height=38, corner_radius=T.RADIUS_CONTROL, fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, font=T.font(11, "bold"), command=imprimir).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        ctk.CTkButton(btns, text="WhatsApp", height=38, corner_radius=T.RADIUS_CONTROL, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=enviar_wa).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(4, 0))

    def anular_venta_seleccionada(self):
        ok_adm, _ = self.app.solicitar_autorizacion_admin("Anular una venta requiere autorización de Administrador.")
        if not ok_adm:
            return
        seleccion = self.tabla_reporte.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona una transacción para anularla.")
            return
        valores = self.tabla_reporte.item(seleccion[0])["values"]
        venta_id = int(valores[0])
        if not messagebox.askyesno("Confirmar Anulación", f"¿Anular la venta ID {venta_id} ({valores[2]})?\nLas unidades volverán al inventario."):
            return
        uid = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1
        exito, msg = database.anular_venta(venta_id, usuario_id=uid)
        if exito:
            if hasattr(self.app, "pos_controller") and hasattr(self.app.pos_controller, "invalidar_cache_catalogo"):
                self.app.pos_controller.invalidar_cache_catalogo()
            messagebox.showinfo("Éxito", msg)
            self.reporte_actualizar_datos()
        else:
            messagebox.showerror("Error", msg)

    def devolver_venta_parcial(self):
        ok_adm, _ = self.app.solicitar_autorizacion_admin("Realizar una devolución parcial requiere autorización de Administrador.")
        if not ok_adm:
            return
        seleccion = self.tabla_reporte.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona una transacción para devolución parcial.")
            return
        valores = self.tabla_reporte.item(seleccion[0])["values"]
        venta_id = int(valores[0])
        cant_original = int(valores[3])
        if cant_original <= 1:
            messagebox.showinfo("Atención", "Esta venta solo tiene 1 unidad. Usa 'Anular'.")
            return
        cant_str = simpledialog.askstring("Devolución Parcial", f"¿Cuántas unidades de '{valores[2]}' devolver? (Máx {cant_original - 1})")
        if not cant_str:
            return
        try:
            cant_devolver = int(cant_str)
        except ValueError:
            messagebox.showerror("Error", "Ingresa un número válido.")
            return
        uid = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1
        exito, msg = database.devolucion_parcial(venta_id, cant_devolver, usuario_id=uid)
        if exito:
            if hasattr(self.app, "pos_controller") and hasattr(self.app.pos_controller, "invalidar_cache_catalogo"):
                self.app.pos_controller.invalidar_cache_catalogo()
            messagebox.showinfo("Éxito", msg)
            self.reporte_actualizar_datos()
        else:
            messagebox.showerror("Error", msg)

    def generar_corte_caja(self):
        fecha_hoy = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
        resumen = database.obtener_resumen_ventas("Hoy")
        negocio = ((self.app.config or {}).get("nombre_empresa") or "MI NEGOCIO").upper()

        lineas = [
            f"=== CORTE DEL DIA - {negocio} ===",
            f"Fecha: {fecha_hoy}",
            "--------------------------------",
            f"Total Ventas:   {T.fmt_cop(resumen['total'])}",
            f"Items Vendidos: {resumen['cant']}",
            "--------------------------------",
            "DESGLOSE POR MEDIO DE PAGO:",
            f"  Efectivo:      {T.fmt_cop(resumen['efe'])}",
            f"  Nequi:         {T.fmt_cop(resumen['nequi'])}",
            f"  Daviplata:     {T.fmt_cop(resumen['daviplata'])}",
            f"  Transferencia: {T.fmt_cop(resumen['transferencia'])}",
            f"  Datafono:      {T.fmt_cop(resumen['datafono'])}",
            f"  Fiado:         {T.fmt_cop(resumen['fiado'])}",
            "--------------------------------",
            f"Descuentos:     {T.fmt_cop(resumen['descuentos'])}",
            f"Propinas:       {T.fmt_cop(resumen['propinas'])}",
        ]
        if self._es_admin():
            lineas.append(f"Utilidad Est.:  {T.fmt_cop(resumen['utilidad'])}")
        lineas.append("================================")
        texto_corte = "\n".join(lineas) + "\n"

        win = crear_dialogo(self.app.root, "Corte del Día", 410, 480)

        ctk.CTkLabel(win, text="Corte de Ventas del Día", font=T.font(14, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=12)
        txt = ctk.CTkTextbox(win, font=("Consolas", 10), fg_color=T.SURFACE_BG, text_color=T.TEXT_PRIMARY, border_color=T.BORDER_SUBTLE, border_width=1)
        txt.pack(pady=5, padx=16, fill=tk.BOTH, expand=True)
        txt.insert(tk.END, texto_corte)
        txt.configure(state="disabled")

        def imprimir():
            impresora = (self.app.config or {}).get("impresora_ticket", "")
            if not impresora:
                messagebox.showerror("Error", "No hay impresora configurada en Ajustes.", parent=win)
                return
            from utils.printer import enviar_impresion_directa
            exito, msg = enviar_impresion_directa(impresora, texto_corte)
            if exito:
                messagebox.showinfo("Éxito", msg, parent=win)
                win._cerrar_seguro()
            else:
                messagebox.showerror("Error", msg, parent=win)

        def enviar_wa():
            tel = (self.app.config or {}).get("whatsapp_dueno", "").strip()
            if not tel:
                tel = simpledialog.askstring("WhatsApp", "Número de WhatsApp destino (ej: 3001234567):", parent=win)
            if tel:
                abrir_whatsapp(tel, texto_corte)

        frame_btns = ctk.CTkFrame(win, fg_color="transparent")
        frame_btns.pack(fill=tk.X, padx=16, pady=12)
        ctk.CTkButton(frame_btns, text="Imprimir", height=38, corner_radius=T.RADIUS_CONTROL, fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, font=T.font(11, "bold"), command=imprimir).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        ctk.CTkButton(frame_btns, text="WhatsApp", height=38, corner_radius=T.RADIUS_CONTROL, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=enviar_wa).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(4, 0))

    def exportar_reporte_csv(self):
        filtro = self.combo_filtro_fecha.get()
        ventas = database.obtener_ventas_reporte(filtro, fecha_especifica=self._filtro_fecha_especifica)
        if not ventas:
            messagebox.showinfo("Exportar", "No hay registros de ventas para exportar.")
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("Archivos CSV", "*.csv")], title="Guardar Reporte CSV", initialfile=f"Reporte_Ventas_{filtro.replace(' ', '_')}.csv")
        if not ruta:
            return
        try:
            with open(ruta, mode='w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f, delimiter=';')
                writer.writerow(["ID Venta", "Cuenta", "Referencia", "Producto", "Cantidad", "Precio Unitario", "Descuento", "Total Venta", "Fecha", "Método de Pago"])
                for v in ventas:
                    cuenta = v[17] if len(v) > 17 and v[17] else "Mostrador"
                    writer.writerow([v[0], cuenta, v[1] or "---", v[2], v[3], f"{v[4]:.2f}", f"{v[8]:.2f}", f"{v[5]:.2f}", v[6], v[7]])
            messagebox.showinfo("Exportación Exitosa", f"Guardado en:\n{ruta}")
        except Exception as e:
            messagebox.showerror("Error al guardar", str(e))

    def exportar_reporte_pdf(self):
        filtro = self.combo_filtro_fecha.get()
        ventas = database.obtener_ventas_reporte(filtro, fecha_especifica=self._filtro_fecha_especifica)
        if not ventas:
            messagebox.showinfo("Exportar", "No hay registros de ventas para exportar.")
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("Archivos PDF", "*.pdf")], title="Guardar Reporte PDF", initialfile=f"Reporte_Ventas_{filtro.replace(' ', '_')}.pdf")
        if not ruta:
            return
        try:
            from utils.pdf_export import generar_reporte_pdf
            resumen = database.obtener_resumen_ventas(filtro, fecha_especifica=self._filtro_fecha_especifica)
            nombre_emp = (self.app.config or {}).get("nombre_empresa", "")
            if generar_reporte_pdf(ruta, filtro, resumen, ventas, nombre_empresa=nombre_emp):
                messagebox.showinfo("Exportación Exitosa", f"PDF guardado en:\n{ruta}")
        except Exception as e:
            messagebox.showerror("Error al guardar", str(e))

    # ==========================================
    # TABLERO DE ANALÍTICAS (tokens.json + trazos/etiquetas accesibles)
    # ==========================================
    def construir_tab_analiticas(self):
        frame_controles = ctk.CTkFrame(
            self.tab_analiticas, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL, height=64
        )
        frame_controles.pack(fill=tk.X, padx=20, pady=(16, 10))
        frame_controles.pack_propagate(False)

        ctk.CTkLabel(frame_controles, text="Analíticas", font=T.font(20, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT, padx=16, pady=14)
        self.lbl_analitica_meta = ctk.CTkLabel(
            frame_controles, text="Período: Este Mes  ·  Unidad: Pesos colombianos (COP)",
            font=T.font(10, "bold"), text_color=T.TEXT_MUTED
        )
        self.lbl_analitica_meta.pack(side=tk.LEFT, padx=8)

        self.combo_filtro_analitica = ctk.CTkComboBox(
            frame_controles, values=["Hoy", "Últimos 7 días", "Este Mes", "Todo"],
            font=T.font(10, "bold"), height=34, width=136,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            command=lambda e: self.analitica_actualizar_datos()
        )
        self.combo_filtro_analitica.pack(side=tk.RIGHT, padx=(6, 16))
        self.combo_filtro_analitica.set("Este Mes")
        ctk.CTkLabel(frame_controles, text="Período:", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(side=tk.RIGHT)

        self.frame_graficos = ctk.CTkFrame(self.tab_analiticas, fg_color="transparent")
        self.frame_graficos.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 16))
        self.frame_graficos.columnconfigure(0, weight=1)
        self.frame_graficos.columnconfigure(1, weight=1)
        self.frame_graficos.rowconfigure(0, weight=1)

    def analitica_actualizar_datos(self):
        for widget in self.frame_graficos.winfo_children():
            widget.destroy()

        if not self._es_admin():
            ctk.CTkLabel(
                self.frame_graficos, text="Las analíticas financieras son exclusivas del Administrador.",
                font=T.font(14, "bold"), text_color=T.TEXT_MUTED
            ).grid(row=0, column=0, columnspan=2, pady=80)
            return

        filtro = self.combo_filtro_analitica.get()
        self.lbl_analitica_meta.configure(text=f"Período: {filtro}  ·  Unidad: Pesos colombianos (COP)")

        bg_card = T.resolve(T.SURFACE_BG)
        txt_pri = T.resolve(T.TEXT_PRIMARY)
        txt_sec = T.resolve(T.TEXT_MUTED)
        border_c = T.resolve(T.BORDER_SUBTLE)
        accent_line = T.GOLD if T.is_dark() else T.AMBER
        bar_main = T.GOLD if T.is_dark() else T.COAL

        frame_izq = ctk.CTkFrame(self.frame_graficos, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
        frame_izq.grid(row=0, column=0, padx=(0, 8), pady=5, sticky="nsew")

        frame_der_up = ctk.CTkFrame(self.frame_graficos, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
        frame_der_up.grid(row=0, column=1, padx=(8, 0), pady=5, sticky="nsew")

        self.frame_graficos.rowconfigure(1, weight=1)
        frame_inf = ctk.CTkFrame(self.frame_graficos, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
        frame_inf.grid(row=1, column=0, columnspan=2, padx=0, pady=(10, 5), sticky="nsew")

        ventas = database.obtener_ventas_reporte(filtro)
        resumen = database.obtener_resumen_ventas(filtro)

        from matplotlib.ticker import FuncFormatter, MaxNLocator

        # 1. Tendencia de Ingresos con etiquetas de valor exacto y marcador
        fig_t = Figure(figsize=(5, 3), dpi=90)
        fig_t.patch.set_facecolor(bg_card)
        ax_t = fig_t.add_subplot(111)
        ax_t.set_facecolor(bg_card)

        datos_tiempo = {}
        for v in reversed(ventas):
            fecha_str = str(v[6]).split(" ")[0]
            datos_tiempo[fecha_str] = datos_tiempo.get(fecha_str, 0.0) + float(v[5])

        if datos_tiempo:
            fechas_plot = list(datos_tiempo.keys())[-10:]
            montos_plot = [datos_tiempo[f] for f in fechas_plot]
            fechas_labels = [datetime.datetime.strptime(f, "%Y-%m-%d").strftime("%d/%m") if "-" in f else f for f in fechas_plot]
            ax_t.plot(fechas_labels, montos_plot, marker='o', linestyle='-', color=accent_line, linewidth=2.4, markersize=6, label="Ingresos (COP)")
            ax_t.fill_between(fechas_labels, montos_plot, color=accent_line, alpha=0.14)
            for xl, yv in zip(fechas_labels, montos_plot):
                ax_t.annotate(T.fmt_cop(yv), (xl, yv), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=7.5, color=txt_pri, weight="bold")
            max_m = max(montos_plot) if montos_plot else 1000.0
            ax_t.set_ylim(bottom=0, top=max(max_m * 1.28, 1000.0))
            ax_t.yaxis.set_major_formatter(FuncFormatter(lambda val, _pos: T.fmt_cop(val)))
            ax_t.yaxis.set_major_locator(MaxNLocator(nbins=5))
        else:
            ax_t.text(0.5, 0.5, "Sin datos registrados en este período", ha='center', va='center', color=txt_sec, fontsize=9)
            ax_t.set_xticks([])
            ax_t.set_yticks([])

        ax_t.set_title(f"Evolución de Ingresos — {filtro} (COP)", fontsize=10, weight='bold', color=txt_pri, pad=10)
        ax_t.spines['top'].set_visible(False)
        ax_t.spines['right'].set_visible(False)
        ax_t.spines['left'].set_color(border_c)
        ax_t.spines['bottom'].set_color(border_c)
        ax_t.tick_params(axis='both', colors=txt_sec, labelsize=8)
        ax_t.grid(axis='y', linestyle='--', alpha=0.4, color=border_c)
        fig_t.tight_layout()
        FigureCanvasTkAgg(fig_t, master=frame_izq).get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # 2. Medios de Pago (barras horizontales con patrón + valor exacto + porcentaje, accesible sin depender solo del color)
        fig_p = Figure(figsize=(4.8, 3), dpi=90)
        fig_p.patch.set_facecolor(bg_card)
        ax_p = fig_p.add_subplot(111)
        ax_p.set_facecolor(bg_card)

        datos_pagos = {k: v for k, v in resumen.get("desglose", {}).items() if v > 0}
        if datos_pagos:
            pares = sorted(datos_pagos.items(), key=lambda x: x[1])
            labels = [k for k, _ in pares]
            valores = [v for _, v in pares]
            tot_p = sum(valores) or 1.0
            paleta = [T.GOLD, T.COAL if not T.is_dark() else T.SUN, T.resolve(T.INFO_TEXT), T.resolve(T.SUCCESS_TEXT), T.resolve(T.WARNING_TEXT), T.resolve(T.BORDER_STRONG)]
            tramas = ["", "//", "..", "xx", "--", "\\\\"]
            bars = ax_p.barh(labels, valores, height=0.55)
            for idx, (bar, val) in enumerate(zip(bars, valores)):
                bar.set_facecolor(paleta[idx % len(paleta)])
                bar.set_edgecolor(bg_card)
                bar.set_hatch(tramas[idx % len(tramas)])
                pct = (val / tot_p) * 100.0
                ax_p.text(val * 1.02, bar.get_y() + bar.get_height() / 2, f" {T.fmt_cop(val)} ({pct:.0f}%)", ha='left', va='center', color=txt_pri, fontsize=8, weight='bold')
            ax_p.set_xlim(0, max(valores) * 1.56)
            ax_p.xaxis.set_major_formatter(FuncFormatter(lambda val, _pos: T.fmt_cop(val)))
            ax_p.xaxis.set_major_locator(MaxNLocator(nbins=4))
        else:
            ax_p.text(0.5, 0.5, "Sin datos de cobros en este período", ha='center', va='center', color=txt_sec, fontsize=9)
            ax_p.set_xticks([])
            ax_p.set_yticks([])

        ax_p.set_title(f"Cobros por Medio de Pago — {filtro} (COP)", fontsize=10, weight='bold', color=txt_pri, pad=10)
        ax_p.spines['top'].set_visible(False)
        ax_p.spines['right'].set_visible(False)
        ax_p.spines['left'].set_color(border_c)
        ax_p.spines['bottom'].set_color(border_c)
        ax_p.tick_params(axis='both', colors=txt_sec, labelsize=8)
        fig_p.tight_layout()
        FigureCanvasTkAgg(fig_p, master=frame_der_up).get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # 3. Top 5 Productos (con unidades exactas enteras)
        fig_pr = Figure(figsize=(8, 2.5), dpi=90)
        fig_pr.patch.set_facecolor(bg_card)
        ax_pr = fig_pr.add_subplot(111)
        ax_pr.set_facecolor(bg_card)

        datos_prods = {}
        for v in ventas:
            datos_prods[v[2]] = datos_prods.get(v[2], 0) + int(v[3])

        if datos_prods:
            top5 = sorted(datos_prods.items(), key=lambda x: x[1], reverse=True)[:5]
            top5.reverse()
            nombres_cortos = [(n[:24] + "…") if len(n) > 25 else n for n, _ in top5]
            cants = [c for _, c in top5]
            bars = ax_pr.barh(nombres_cortos, cants, color=bar_main, height=0.58)
            for bar in bars:
                w = bar.get_width()
                ax_pr.text(w + 0.08, bar.get_y() + bar.get_height() / 2, f"{int(w)} uds", ha='left', va='center', color=txt_pri, fontsize=8.5, weight='bold')
            ax_pr.set_xlim(0, max(max(cants) * 1.25, 1))
            ax_pr.xaxis.set_major_locator(MaxNLocator(integer=True))
        else:
            ax_pr.text(0.5, 0.5, "Sin datos de productos vendidos en este período", ha='center', va='center', color=txt_sec, fontsize=9)
            ax_pr.set_xticks([])
            ax_pr.set_yticks([])

        ax_pr.set_title(f"Top 5 Productos Más Vendidos — {filtro} (Unidades)", fontsize=10, weight='bold', color=txt_pri, pad=10)
        ax_pr.spines['top'].set_visible(False)
        ax_pr.spines['right'].set_visible(False)
        ax_pr.spines['left'].set_color(border_c)
        ax_pr.spines['bottom'].set_color(border_c)
        ax_pr.tick_params(axis='both', colors=txt_sec, labelsize=8)
        fig_pr.tight_layout()
        FigureCanvasTkAgg(fig_pr, master=frame_inf).get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
