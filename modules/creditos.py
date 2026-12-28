"""
Módulo de Cuentas por Cobrar (Créditos / Fiados) con abonos multimétodo,
cálculo previo de saldo resultante, historial de abonos y recordatorio por WhatsApp.
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import customtkinter as ctk
import database
from utils.tickets import abrir_whatsapp
from utils import theme as T
from utils.ui_components import aplicar_tags_treeview, crear_dialogo


class CreditosTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_creditos
        self.cuentas_cache = []
        self.construir_tab()
        self.cargar_datos()

    def construir_tab(self):
        frame_controles = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_controles.pack(fill=tk.X, padx=20, pady=(16, 10))

        ctk.CTkLabel(frame_controles, text="Créditos", font=T.font(22, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        self.lbl_total_cartera = ctk.CTkLabel(frame_controles, text="Por cobrar: $0", font=T.font(13, "bold"), text_color=T.DANGER_TEXT)
        self.lbl_total_cartera.pack(side=tk.LEFT, padx=20, pady=(4, 0))

        self.btn_recargar = ctk.CTkButton(
            frame_controles, text="Recargar", width=94, height=36, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"), command=self.cargar_datos
        )
        self.btn_recargar.pack(side=tk.RIGHT, padx=(6, 0))

        self.entry_buscar = ctk.CTkEntry(
            frame_controles, width=240, height=36, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY,
            placeholder_text="Buscar cliente o teléfono..."
        )
        self.entry_buscar.pack(side=tk.RIGHT, padx=6)
        self.entry_buscar.bind("<KeyRelease>", lambda e: self._filtrar_tabla())

        frame_tabla = ctk.CTkFrame(self.tab, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=20, pady=4)

        inner_tbl = ctk.CTkFrame(frame_tabla, fg_color="transparent")
        inner_tbl.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        columnas = ("id", "cliente", "telefono", "monto", "saldo", "estado", "fecha", "notas")
        self.tabla = ttk.Treeview(inner_tbl, columns=columnas, show="headings")

        headers = [
            ("ID", 44), ("Cliente", 170), ("Teléfono", 110), ("Monto Original", 114),
            ("Saldo Pendiente", 118), ("Estado", 88), ("Fecha", 132), ("Detalle", 160)
        ]
        for col, (texto, ancho) in zip(columnas, headers):
            self.tabla.heading(col, text=texto)
            anc = tk.E if col in ("monto", "saldo") else (tk.W if col in ("cliente", "notas") else tk.CENTER)
            self.tabla.column(col, width=ancho, minwidth=44, anchor=anc)

        aplicar_tags_treeview(self.tabla)

        scroll_y = ttk.Scrollbar(inner_tbl, orient=tk.VERTICAL, command=self.tabla.yview)
        scroll_x = ttk.Scrollbar(inner_tbl, orient=tk.HORIZONTAL, command=self.tabla.xview)
        self.tabla.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)

        frame_acciones = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_acciones.pack(fill=tk.X, padx=20, pady=(10, 16))

        ctk.CTkButton(
            frame_acciones, text="Historial de Abonos", height=40, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=self.ver_historial_abonos
        ).pack(side=tk.LEFT, padx=(0, 8))

        ctk.CTkButton(
            frame_acciones, text="Cobrar por WhatsApp", height=40, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.SURFACE_BG, hover_color=T.SURFACE_SUBTLE, border_color=T.BORDER_STRONG, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=self.cobrar_whatsapp
        ).pack(side=tk.LEFT, padx=4)

        ctk.CTkButton(
            frame_acciones, text="Registrar Abono", fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER,
            text_color=T.PRIMARY_TEXT, font=T.font(12, "bold"), height=T.HEIGHT_BUTTON, width=180,
            corner_radius=T.RADIUS_CONTROL, command=self.registrar_abono
        ).pack(side=tk.RIGHT, padx=4)

    def cargar_datos(self):
        aplicar_tags_treeview(self.tabla)
        self.cuentas_cache = database.obtener_cuentas_cobrar()
        total_pendiente = sum(float(c[3]) for c in self.cuentas_cache if c[4] == "Pendiente")
        self.lbl_total_cartera.configure(text=f"Por cobrar: {T.fmt_cop(total_pendiente)}")
        self._filtrar_tabla()

    def _filtrar_tabla(self):
        filtro = self.entry_buscar.get().strip().lower() if hasattr(self, "entry_buscar") else ""
        for item in self.tabla.get_children():
            self.tabla.delete(item)
        for c in self.cuentas_cache:
            if filtro and filtro not in str(c[1]).lower() and filtro not in str(c[6]).lower():
                continue
            tag = "pendiente" if c[4] == "Pendiente" else "pagado"
            self.tabla.insert("", tk.END, values=(
                c[0], c[1], c[6] or "---", T.fmt_cop(c[2]), T.fmt_cop(c[3]), c[4], str(c[5])[:16], c[7] or ""
            ), tags=(tag,))

    def registrar_abono(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona una cuenta para abonar.")
            return

        vals = self.tabla.item(seleccion[0])["values"]
        cuenta_id = int(vals[0])
        cliente = vals[1]
        estado = vals[5]
        if estado == "Pagado":
            messagebox.showinfo("Atención", "Esta cuenta ya está totalmente pagada.")
            return

        cuenta = next((c for c in self.cuentas_cache if c[0] == cuenta_id), None)
        saldo_actual = float(cuenta[3]) if cuenta else 0.0

        win = crear_dialogo(self.app.root, f"Registrar Abono — {cliente}", 410, 355)

        hdr = ctk.CTkFrame(win, fg_color=T.COAL, corner_radius=0, height=52)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        ctk.CTkLabel(hdr, text=f"ABONO · {cliente.upper()}", font=T.font(12, "bold"), text_color=T.GOLD).pack(pady=14)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill=tk.BOTH, expand=True, padx=24, pady=14)

        ctk.CTkLabel(body, text=f"Saldo actual: {T.fmt_cop(saldo_actual)}", font=T.font(12, "bold"), text_color=T.DANGER_TEXT).pack(anchor=tk.W, pady=(0, 8))

        ctk.CTkLabel(body, text="Monto a abonar ($):", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W)
        row_m = ctk.CTkFrame(body, fg_color="transparent")
        row_m.pack(fill=tk.X, pady=(2, 6))
        ent_monto = ctk.CTkEntry(row_m, font=T.font(13, "bold"), height=38, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        ent_monto.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ent_monto.insert(0, f"{saldo_actual:.0f}")

        lbl_saldo_res = ctk.CTkLabel(body, text="● Saldo resultante: $0 (Cuenta saldada)", font=T.font(11, "bold"), text_color=T.SUCCESS_TEXT)

        def actualizar_resultante(_e=None):
            try:
                m = float((ent_monto.get() or "0").replace(",", "").replace("$", ""))
                restante = saldo_actual - m
                if m <= 0:
                    lbl_saldo_res.configure(text="Ingresa un importe mayor a $0", text_color=T.WARNING_TEXT)
                elif restante < -0.01:
                    lbl_saldo_res.configure(text=f"■ El abono supera el saldo por {T.fmt_cop(abs(restante))}", text_color=T.DANGER_TEXT)
                elif restante <= 0.01:
                    lbl_saldo_res.configure(text="● Saldo resultante: $0 (Cuenta saldada)", text_color=T.SUCCESS_TEXT)
                else:
                    lbl_saldo_res.configure(text=f"▲ Saldo resultante: {T.fmt_cop(restante)}", text_color=T.WARNING_TEXT)
            except ValueError:
                lbl_saldo_res.configure(text="Monto inválido", text_color=T.DANGER_TEXT)

        ctk.CTkButton(
            row_m, text="Total", width=70, height=38, corner_radius=T.RADIUS_CONTROL,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.TEXT_PRIMARY, font=T.font(10, "bold"),
            command=lambda: (ent_monto.delete(0, tk.END), ent_monto.insert(0, f"{saldo_actual:.0f}"), actualizar_resultante())
        ).pack(side=tk.RIGHT)
        ent_monto.bind("<KeyRelease>", actualizar_resultante)

        lbl_saldo_res.pack(anchor=tk.W, pady=(0, 10))

        ctk.CTkLabel(body, text="Medio de Pago:", font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W)
        combo_mp = ctk.CTkComboBox(body, values=database.METODOS_PAGO_INDIVIDUALES, height=36, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        combo_mp.pack(fill=tk.X, pady=(2, 16))
        combo_mp.set("Efectivo")

        def confirmar():
            try:
                monto = float(ent_monto.get().replace(",", "").replace("$", ""))
            except ValueError:
                messagebox.showerror("Error", "Monto inválido.", parent=win)
                return
            ok, msg, nuevo_saldo = database.registrar_abono_cuenta(cuenta_id, monto, combo_mp.get())
            if ok:
                messagebox.showinfo("Abono Registrado", f"{msg}\nNuevo saldo: {T.fmt_cop(nuevo_saldo)}", parent=win)
                win._cerrar_seguro()
                self.cargar_datos()
            else:
                messagebox.showerror("Error", msg, parent=win)

        ctk.CTkButton(body, text="Confirmar Abono", height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(12, "bold"), command=confirmar).pack(fill=tk.X)

    def ver_historial_abonos(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona una cuenta primero.")
            return
        vals = self.tabla.item(seleccion[0])["values"]
        cuenta_id, cliente = int(vals[0]), vals[1]
        abonos = database.obtener_abonos_cuenta(cuenta_id)

        win = crear_dialogo(self.app.root, f"Historial de Abonos — {cliente}", 480, 360)

        ctk.CTkLabel(win, text=f"Abonos de {cliente} (Cuenta #{cuenta_id})", font=T.font(13, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=14)
        tbl = ttk.Treeview(win, columns=("id", "fecha", "monto", "metodo"), show="headings")
        for col, txt, w in [("id", "#", 46), ("fecha", "Fecha", 145), ("monto", "Monto", 110), ("metodo", "Medio", 110)]:
            tbl.heading(col, text=txt)
            tbl.column(col, width=w, anchor=tk.E if col == "monto" else tk.CENTER)
        tbl.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 16))

        for ab in abonos:
            tbl.insert("", tk.END, values=(ab[0], str(ab[1])[:16], T.fmt_cop(ab[2]), ab[3]))

    def cobrar_whatsapp(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona una cuenta pendiente.")
            return
        vals = self.tabla.item(seleccion[0])["values"]
        if vals[5] == "Pagado":
            messagebox.showinfo("Atención", "Esta cuenta ya está pagada.")
            return
        cliente = vals[1]
        tel = vals[2] if vals[2] != "---" else ""
        saldo = vals[4]
        if not tel:
            tel = simpledialog.askstring("WhatsApp", f"Número de WhatsApp de {cliente}:", parent=self.tab)
        if not tel:
            return
        negocio = (self.app.config or {}).get("nombre_empresa", "nuestro negocio")
        mensaje = (
            f"Hola {cliente}, te saludamos de *{negocio}*.\n"
            f"Te recordamos amablemente que tienes un saldo pendiente de *{saldo}* en tu cuenta.\n"
            f"Puedes cancelar en efectivo, Nequi o Daviplata. ¡Muchas gracias!"
        )
        abrir_whatsapp(tel, mensaje)
