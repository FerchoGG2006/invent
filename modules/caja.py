"""
Módulo de Caja y Turnos con control antifraude:
- Apertura de turno asociada al usuario actual
- Registro de Gastos/Egresos (hielo, domicilios, insumos, pagos proveedor) e Ingresos extra
- Cierre de Caja CIEGO para cajeros con arqueo rápido por denominación de billetes colombianos
- Desglose exacto por Efectivo, Nequi, Daviplata, Transferencia, Datáfono y Fiado
- Envío de cierre por WhatsApp al dueño e Historial de Turnos Nocturnos
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import customtkinter as ctk
import database
from utils.tickets import generar_texto_cierre_turno, abrir_whatsapp
from utils.branding import BRAND_DARK, BRAND_GOLD_LIGHT
from utils import theme as T


DENOMINACIONES_COP = [100000, 50000, 20000, 10000, 5000, 2000, 1000]


class CajaTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_caja
        self.turno_actual = None
        self.construir_tab()

    def _es_admin(self):
        return self.app.es_admin() if hasattr(self.app, "es_admin") else True

    def construir_tab(self):
        # Panel Izquierdo (Control y Resumen)
        frame_control = ctk.CTkScrollableFrame(
            self.tab, width=340, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12
        )
        frame_control.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 8), pady=10)

        ctk.CTkLabel(frame_control, text="CAJA Y TURNOS", font=("Segoe UI", 13, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=(12, 6))

        # Tarjeta de Estado
        self.frame_estado = ctk.CTkFrame(frame_control, fg_color=T.DANGER_SOFT_BG, border_color=T.DANGER_SOFT_BORDER, border_width=1, corner_radius=10)
        self.frame_estado.pack(fill=tk.X, padx=14, pady=6)

        self.lbl_estado_titulo = ctk.CTkLabel(self.frame_estado, text="ESTADO DEL TURNO", font=("Segoe UI", 9, "bold"), text_color=T.DANGER_TEXT)
        self.lbl_estado_titulo.pack(pady=(8, 0))
        self.lbl_estado_valor = ctk.CTkLabel(self.frame_estado, text="CERRADO", font=("Segoe UI", 17, "bold"), text_color=T.DANGER_TEXT)
        self.lbl_estado_valor.pack(pady=(0, 2))
        self.lbl_turno_meta = ctk.CTkLabel(self.frame_estado, text="", font=("Segoe UI", 9), text_color=T.TEXT_MUTED)
        self.lbl_turno_meta.pack(pady=(0, 8))

        # Monto base
        ctk.CTkLabel(frame_control, text="Base / Sencillo de Apertura ($)", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, padx=14, pady=(10, 3))
        self.entry_apertura = ctk.CTkEntry(frame_control, font=("Segoe UI", 12, "bold"), height=36, corner_radius=8, justify="center")
        self.entry_apertura.pack(fill=tk.X, padx=14)
        self.entry_apertura.insert(0, "0")

        self.btn_abrir_turno = ctk.CTkButton(
            frame_control, text="Abrir Turno", font=("Segoe UI", 12, "bold"),
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=40, corner_radius=9, command=self.abrir_turno
        )
        self.btn_abrir_turno.pack(fill=tk.X, padx=14, pady=(12, 6))

        # Botones de Gasto / Ingreso rápido (neutros)
        frame_movs = ctk.CTkFrame(frame_control, fg_color="transparent")
        frame_movs.pack(fill=tk.X, padx=14, pady=4)
        self.btn_egreso = ctk.CTkButton(
            frame_movs, text="Registrar Gasto", font=("Segoe UI", 10, "bold"),
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, height=34, corner_radius=8,
            state=tk.DISABLED, command=lambda: self.modal_movimiento("Egreso")
        )
        self.btn_egreso.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        self.btn_ingreso = ctk.CTkButton(
            frame_movs, text="+ Ingreso", font=("Segoe UI", 10, "bold"),
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, height=34, corner_radius=8,
            state=tk.DISABLED, command=lambda: self.modal_movimiento("Ingreso")
        )
        self.btn_ingreso.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(4, 0))

        self.btn_cerrar_turno = ctk.CTkButton(
            frame_control, text="Cerrar Turno (Arqueo)", font=("Segoe UI", 11, "bold"),
            fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1,
            text_color=T.DANGER_TEXT, height=38, corner_radius=9,
            state=tk.DISABLED, command=self.cerrar_turno
        )
        self.btn_cerrar_turno.pack(fill=tk.X, padx=14, pady=(6, 10))

        # Resumen en vivo del turno
        self.frame_resumen = ctk.CTkFrame(frame_control, fg_color=T.SURFACE_SUBTLE, corner_radius=10, border_color=T.BORDER_SUBTLE, border_width=1)
        self.frame_resumen.pack(fill=tk.X, padx=14, pady=6)

        ctk.CTkLabel(self.frame_resumen, text="RESUMEN DEL TURNO", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, padx=12, pady=(8, 4))
        self.lbl_resumen_detalle = ctk.CTkLabel(
            self.frame_resumen, text="Sin turno activo", font=("Consolas", 10),
            text_color=T.TEXT_SECONDARY, justify=tk.LEFT, anchor="w"
        )
        self.lbl_resumen_detalle.pack(fill=tk.X, padx=12, pady=(0, 10))

        # Botones de WhatsApp e Historial (neutros limpios)
        self.btn_whatsapp_turno = ctk.CTkButton(
            frame_control, text="Enviar Resumen por WhatsApp", font=("Segoe UI", 10, "bold"),
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, height=34, corner_radius=8,
            state=tk.DISABLED, command=self.enviar_resumen_whatsapp
        )
        self.btn_whatsapp_turno.pack(fill=tk.X, padx=14, pady=(6, 4))

        self.btn_historial_turnos = ctk.CTkButton(
            frame_control, text="Historial de Turnos", font=("Segoe UI", 10, "bold"),
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, height=34, corner_radius=8,
            command=self.mostrar_historial_turnos
        )
        self.btn_historial_turnos.pack(fill=tk.X, padx=14, pady=(2, 14))

        # Panel Derecho (Movimientos del turno)
        frame_grid = ctk.CTkFrame(
            self.tab, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12
        )
        frame_grid.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(4, 10), pady=10)

        header_movs = ctk.CTkFrame(frame_grid, fg_color="transparent")
        header_movs.pack(fill=tk.X, padx=18, pady=(14, 8))
        ctk.CTkLabel(header_movs, text="Movimientos y Ventas del Turno Actual", font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)
        ctk.CTkButton(
            header_movs, text="Actualizar", width=90, height=28, corner_radius=8,
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 10, "bold"), command=self.verificar_estado
        ).pack(side=tk.RIGHT)

        frame_tbl = ctk.CTkFrame(frame_grid, fg_color="transparent")
        frame_tbl.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 18))

        columnas = ("id", "fecha", "tipo", "metodo", "monto", "descripcion")
        self.tabla = ttk.Treeview(frame_tbl, columns=columnas, show="headings", height=15)
        headers = [
            ("Ref", 55), ("Fecha / Hora", 135), ("Tipo", 90),
            ("Medio", 100), ("Monto ($)", 110), ("Descripción", 240)
        ]
        for col, (texto, ancho) in zip(columnas, headers):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, anchor=tk.CENTER if col in ("id", "monto", "tipo", "metodo") else tk.W)

        scroll = ttk.Scrollbar(frame_tbl, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll.set)
        self.tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.tabla.tag_configure("egreso", background="#FEF2F2", foreground="#991B1B")
        self.tabla.tag_configure("ingreso", background="#F0FDF4", foreground="#166534")

        self.verificar_estado()

    def verificar_estado(self):
        res = database.obtener_turno_abierto()
        es_admin = self._es_admin()

        if res:
            self.turno_actual = res[0]
            apertura, fecha_ap, cajero = res[1], res[2], res[3]

            self.frame_estado.configure(fg_color="#D1FAE5")
            self.lbl_estado_titulo.configure(text_color="#065F46")
            self.lbl_estado_valor.configure(text=f"ABIERTO (#{self.turno_actual})", text_color="#059669")
            self.lbl_turno_meta.configure(text=f"Cajero: {cajero}  •  Desde: {str(fecha_ap)[:16]}", text_color="#065F46")

            self.btn_abrir_turno.configure(state=tk.DISABLED)
            self.btn_cerrar_turno.configure(state=tk.NORMAL)
            self.btn_egreso.configure(state=tk.NORMAL)
            self.btn_ingreso.configure(state=tk.NORMAL)
            self.btn_whatsapp_turno.configure(state=tk.NORMAL if es_admin else tk.DISABLED)

            self.entry_apertura.configure(state=tk.NORMAL)
            self.entry_apertura.delete(0, tk.END)
            self.entry_apertura.insert(0, f"{apertura:.0f}")
            self.entry_apertura.configure(state=tk.DISABLED)

            resumen = database.obtener_resumen_turno(self.turno_actual)
            if es_admin:
                texto_res = (
                    f"Tickets:       {resumen['transacciones']}\n"
                    f"Ventas Total:  ${resumen['total_ventas']:,.0f}\n"
                    f"────────────────────────\n"
                    f"Efectivo:      ${resumen['efectivo']:,.0f}\n"
                    f"Nequi:         ${resumen['nequi']:,.0f}\n"
                    f"Daviplata:     ${resumen['daviplata']:,.0f}\n"
                    f"Transferencia: ${resumen['transferencia']:,.0f}\n"
                    f"Datáfono:      ${resumen['datafono']:,.0f}\n"
                    f"Fiado:         ${resumen['fiado']:,.0f}\n"
                    f"────────────────────────\n"
                    f"Gastos Caja:  -${resumen['egresos_efectivo']:,.0f}\n"
                    f"Propinas:      ${resumen['propinas']:,.0f}\n"
                    f"ESPERADO CAJA: ${resumen['esperado_efectivo']:,.0f}"
                )
            else:
                # Modo Cierre Ciego para cajeros: NO muestra esperado en efectivo ni utilidad
                texto_res = (
                    f"Tickets:       {resumen['transacciones']}\n"
                    f"Nequi:         ${resumen['nequi']:,.0f}\n"
                    f"Daviplata:     ${resumen['daviplata']:,.0f}\n"
                    f"Transferencia: ${resumen['transferencia']:,.0f}\n"
                    f"Datáfono:      ${resumen['datafono']:,.0f}\n"
                    f"Gastos Caja:  -${resumen['egresos_efectivo']:,.0f}\n"
                    f"Propinas:      ${resumen['propinas']:,.0f}\n"
                    f"\n🔒 Arqueo de efectivo en\n   modo Cierre Ciego."
                )
            self.lbl_resumen_detalle.configure(text=texto_res)
            self.cargar_movimientos()
        else:
            self.turno_actual = None
            self.frame_estado.configure(fg_color="#FEE2E2")
            self.lbl_estado_titulo.configure(text_color="#991B1B")
            self.lbl_estado_valor.configure(text="CERRADO", text_color="#DC2626")
            self.lbl_turno_meta.configure(text="Abre un turno antes de iniciar ventas", text_color="#991B1B")

            self.btn_abrir_turno.configure(state=tk.NORMAL)
            self.btn_cerrar_turno.configure(state=tk.DISABLED)
            self.btn_egreso.configure(state=tk.DISABLED)
            self.btn_ingreso.configure(state=tk.DISABLED)
            self.btn_whatsapp_turno.configure(state=tk.DISABLED)

            self.entry_apertura.configure(state=tk.NORMAL)
            self.entry_apertura.delete(0, tk.END)
            self.entry_apertura.insert(0, "0")

            self.lbl_resumen_detalle.configure(text="Sin turno abierto.\nIngresa la base de sencillo\ny pulsa 'Abrir Turno'.")
            for item in self.tabla.get_children():
                self.tabla.delete(item)

        self.btn_historial_turnos.configure(state=tk.NORMAL if es_admin else tk.DISABLED)

    def abrir_turno(self):
        try:
            apertura = float((self.entry_apertura.get() or "0").replace(",", "").replace("$", ""))
            if apertura < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Monto base de apertura inválido.", parent=self.tab)
            return

        usuario_id = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1
        ok, msg = database.abrir_turno_caja(usuario_id, apertura)
        if ok:
            messagebox.showinfo("Caja Abierta", msg, parent=self.tab)
            self.verificar_estado()
        else:
            messagebox.showwarning("Atención", msg, parent=self.tab)

    def modal_movimiento(self, tipo):
        if not self.turno_actual:
            return

        win = ctk.CTkToplevel(self.app.root)
        win.title(f"Registrar {tipo} de Caja")
        win.geometry("400x360")
        win.configure(fg_color=("#F8FAFC", "#0F172A"))
        win.grab_set()
        win.update_idletasks()
        win.geometry(f"+{(win.winfo_screenwidth() // 2) - 200}+{(win.winfo_screenheight() // 2) - 180}")

        color_hdr = "#F59E0B" if tipo == "Egreso" else "#0EA5E9"
        titulo = "💸 REGISTRAR GASTO / SALIDA" if tipo == "Egreso" else "➕ REGISTRAR INGRESO EXTRA"
        hdr = ctk.CTkFrame(win, fg_color=color_hdr, corner_radius=0, height=52)
        hdr.pack(fill=tk.X)
        ctk.CTkLabel(hdr, text=titulo, font=("Segoe UI", 12, "bold"), text_color="#FFFFFF").pack(pady=14)

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill=tk.BOTH, expand=True, padx=24, pady=14)

        ctk.CTkLabel(body, text="Monto ($):", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W)
        ent_monto = ctk.CTkEntry(body, font=("Segoe UI", 13, "bold"), height=36, placeholder_text="Ej: 15000")
        ent_monto.pack(fill=tk.X, pady=(2, 10))
        ent_monto.focus_set()

        ctk.CTkLabel(body, text="Concepto / Motivo:", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W)
        ent_desc = ctk.CTkEntry(body, height=34, placeholder_text="Ej: Compra de hielo / Pago domicilio")
        ent_desc.pack(fill=tk.X, pady=(2, 6))

        if tipo == "Egreso":
            frame_chips = ctk.CTkFrame(body, fg_color="transparent")
            frame_chips.pack(fill=tk.X, pady=(0, 10))
            for sug in ["Hielo/Vasos", "Domiciliario", "Proveedor", "Insumos Bar"]:
                ctk.CTkButton(
                    frame_chips, text=sug, width=75, height=24, font=("Segoe UI", 9),
                    fg_color=("#E2E8F0", "#334155"), text_color=("#0F172A", "#F8FAFC"),
                    hover_color=("#CBD5E1", "#475569"),
                    command=lambda s=sug: (ent_desc.delete(0, tk.END), ent_desc.insert(0, s))
                ).pack(side=tk.LEFT, padx=2)

        ctk.CTkLabel(body, text="Medio:", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W)
        combo_mp = ctk.CTkComboBox(body, values=["Efectivo", "Nequi", "Daviplata", "Transferencia"], height=32)
        combo_mp.pack(fill=tk.X, pady=(2, 14))
        combo_mp.set("Efectivo")

        def guardar():
            try:
                monto = float(ent_monto.get().replace(",", "").replace("$", ""))
                if monto <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Error", "Ingresa un monto válido mayor a 0.", parent=win)
                return
            desc = ent_desc.get().strip()
            if not desc:
                messagebox.showwarning("Atención", "Escribe el motivo del movimiento.", parent=win)
                return
            ok, msg = database.registrar_movimiento_caja(self.turno_actual, tipo, monto, desc, combo_mp.get())
            if ok:
                messagebox.showinfo("Registrado", msg, parent=win)
                win.destroy()
                self.verificar_estado()
            else:
                messagebox.showerror("Error", msg, parent=win)

        ctk.CTkButton(body, text="Guardar Movimiento", height=38, corner_radius=9, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=("Segoe UI", 11, "bold"), command=guardar).pack(fill=tk.X)

    def cerrar_turno(self):
        if not self.turno_actual:
            return

        # Advertir si hay mesas abiertas
        mesas_ocupadas = [m for m in database.obtener_mesas() if m["estado"] == "Ocupada"]
        if mesas_ocupadas:
            nombres = ", ".join(m["nombre"] for m in mesas_ocupadas[:5])
            if not messagebox.askyesno(
                "⚠️ Cuentas Abiertas Pendientes",
                f"Aún tienes {len(mesas_ocupadas)} mesa(s)/domicilio(s) sin cobrar ({nombres}).\n\n"
                "¿Deseas cerrar el turno de todas formas?",
                parent=self.tab
            ):
                return

        es_admin = self._es_admin()
        resumen = database.obtener_resumen_turno(self.turno_actual)

        win = ctk.CTkToplevel(self.app.root)
        win.title("Cierre de Turno - Arqueo de Caja")
        win.geometry("460x570")
        win.configure(fg_color=T.CANVAS_BG)
        win.grab_set()
        win.update_idletasks()
        win.geometry(f"+{(win.winfo_screenwidth() // 2) - 230}+{max(20, (win.winfo_screenheight() // 2) - 285)}")

        hdr = ctk.CTkFrame(win, fg_color=BRAND_DARK, corner_radius=0, height=54)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        titulo_hdr = "CIERRE DE TURNO (ARQUEO)" if es_admin else "CIERRE DE TURNO (MODO CIEGO)"
        ctk.CTkLabel(hdr, text=titulo_hdr, font=("Segoe UI", 12, "bold"), text_color=BRAND_GOLD_LIGHT).pack(pady=15)

        body = ctk.CTkScrollableFrame(win, fg_color="transparent")
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        if es_admin:
            ctk.CTkLabel(
                body,
                text=f"Efectivo esperado en caja: ${resumen['esperado_efectivo']:,.0f}",
                font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY
            ).pack(pady=(4, 8))
        else:
            ctk.CTkLabel(
                body,
                text="Cuenta el efectivo físico en tu cajón e ingresa las cantidades.\nEl sistema registrará el arqueo automáticamente.",
                font=("Segoe UI", 10, "italic"), text_color=T.TEXT_MUTED, justify=tk.CENTER
            ).pack(pady=(4, 8))

        # Contador rápido por billetes colombianos
        frame_billetes = ctk.CTkFrame(body, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=10)
        frame_billetes.pack(fill=tk.X, pady=6)
        ctk.CTkLabel(frame_billetes, text="Conteo rápido por billetes (Opcional)", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(pady=(8, 4))

        bill_entries = {}
        ent_monedas = None

        def recalcular_desde_billetes(event=None):
            total = 0.0
            for denom, ent in bill_entries.items():
                try:
                    total += denom * int(ent.get() or 0)
                except ValueError:
                    pass
            try:
                total += float((ent_monedas.get() or "0").replace(",", ""))
            except ValueError:
                pass
            ent_total_real.delete(0, tk.END)
            ent_total_real.insert(0, f"{total:.0f}")

        grid_b = ctk.CTkFrame(frame_billetes, fg_color="transparent")
        grid_b.pack(fill=tk.X, padx=14, pady=(0, 8))
        grid_b.columnconfigure(0, weight=1)
        grid_b.columnconfigure(1, weight=1)

        for idx, denom in enumerate(DENOMINACIONES_COP):
            r = idx // 2
            c = idx % 2
            cel = ctk.CTkFrame(grid_b, fg_color="transparent")
            cel.grid(row=r, column=c, sticky="ew", padx=6, pady=3)
            ctk.CTkLabel(cel, text=f"${denom:,.0f} x", width=78, anchor="w", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
            e = ctk.CTkEntry(cel, width=65, height=26, justify="center")
            e.pack(side=tk.RIGHT)
            e.bind("<KeyRelease>", recalcular_desde_billetes)
            bill_entries[denom] = e

        # Monedas
        cel_m = ctk.CTkFrame(grid_b, fg_color="transparent")
        cel_m.grid(row=len(DENOMINACIONES_COP) // 2, column=len(DENOMINACIONES_COP) % 2, sticky="ew", padx=6, pady=3)
        ctk.CTkLabel(cel_m, text="Monedas ($)", width=78, anchor="w", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
        ent_monedas = ctk.CTkEntry(cel_m, width=65, height=26, justify="center")
        ent_monedas.pack(side=tk.RIGHT)
        ent_monedas.bind("<KeyRelease>", recalcular_desde_billetes)

        ctk.CTkLabel(body, text="TOTAL EFECTIVO FÍSICO CONTADO ($):", font=("Segoe UI", 11, "bold"), text_color=T.TEXT_PRIMARY).pack(anchor=tk.W, pady=(12, 3))
        ent_total_real = ctk.CTkEntry(body, font=("Segoe UI", 16, "bold"), height=42, justify="center")
        ent_total_real.pack(fill=tk.X, pady=(0, 14))
        ent_total_real.focus_set()

        def confirmar_cierre():
            try:
                cierre_real = float((ent_total_real.get() or "").replace(",", "").replace("$", ""))
                if cierre_real < 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Error", "Ingresa un monto físico válido.", parent=win)
                return

            turno_id_cerrado = self.turno_actual
            exito, msg, esperado, diferencia = database.cerrar_turno_caja_mejorado(turno_id_cerrado, cierre_real)
            if not exito:
                messagebox.showerror("Error", msg, parent=win)
                return

            resumen_final = database.obtener_resumen_turno(turno_id_cerrado)
            win.destroy()
            self.verificar_estado()
            self._mostrar_post_cierre(resumen_final, cierre_real, esperado, diferencia, es_admin)

        ctk.CTkButton(
            body, text="Confirmar Cierre de Turno", font=("Segoe UI", 12, "bold"),
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=42, corner_radius=9,
            command=confirmar_cierre
        ).pack(fill=tk.X, pady=(4, 10))

    def _mostrar_post_cierre(self, resumen_final, cierre_real, esperado, diferencia, es_admin):
        texto_cierre_completo = generar_texto_cierre_turno(
            self.app.config, resumen_final, cierre_real=cierre_real, incluir_utilidad=True
        )
        texto_visible = texto_cierre_completo if es_admin else (
            f"TURNO #{resumen_final['turno_id']} CERRADO CON ÉXITO\n\n"
            f"Efectivo declarado: ${cierre_real:,.0f}\n"
            f"Nequi:              ${resumen_final['nequi']:,.0f}\n"
            f"Daviplata:          ${resumen_final['daviplata']:,.0f}\n"
            f"Datáfono:           ${resumen_final['datafono']:,.0f}\n"
            f"Gastos registrados: ${resumen_final['egresos_efectivo']:,.0f}\n\n"
            "El arqueo y cuadre exacto quedaron guardados\npara revisión del administrador."
        )

        win = ctk.CTkToplevel(self.app.root)
        win.title(f"Resumen Cierre Turno #{resumen_final['turno_id']}")
        win.geometry("420x520")
        win.configure(fg_color=T.CANVAS_BG)
        win.grab_set()

        if es_admin:
            if abs(diferencia) < 1:
                banner_txt, banner_txt_col = "CAJA CUADRADA PERFECTAMENTE", "#34D399"
            elif diferencia < 0:
                banner_txt, banner_txt_col = f"FALTANTE EN CAJA: -${abs(diferencia):,.0f}", "#FCA5A5"
            else:
                banner_txt, banner_txt_col = f"SOBRANTE EN CAJA: +${diferencia:,.0f}", BRAND_GOLD_LIGHT
        else:
            banner_txt, banner_txt_col = "TURNO CERRADO (MODO CIEGO)", BRAND_GOLD_LIGHT

        hdr = ctk.CTkFrame(win, fg_color=BRAND_DARK, corner_radius=0, height=54)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        ctk.CTkLabel(hdr, text=banner_txt, font=("Segoe UI", 12, "bold"), text_color=banner_txt_col).pack(pady=15)

        txt = ctk.CTkTextbox(win, font=("Consolas", 10), fg_color=T.SURFACE_BG, text_color=T.TEXT_PRIMARY)
        txt.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)
        txt.insert("1.0", texto_visible)
        txt.configure(state="disabled")

        btns = ctk.CTkFrame(win, fg_color="transparent")
        btns.pack(fill=tk.X, padx=16, pady=(0, 14))

        def imprimir():
            imp = self.app.config.get("impresora_ticket", "") if self.app.config else ""
            if not imp:
                messagebox.showwarning("Impresora", "No hay impresora térmica configurada.", parent=win)
                return
            from utils.printer import enviar_impresion_directa
            ok, m = enviar_impresion_directa(imp, texto_cierre_completo)
            if ok:
                messagebox.showinfo("Impreso", m, parent=win)
            else:
                messagebox.showerror("Error", m, parent=win)

        def enviar_wa():
            tel = (self.app.config or {}).get("whatsapp_dueno", "").strip()
            if not tel:
                tel = simpledialog.askstring("WhatsApp del Dueño", "Ingresa el número de WhatsApp del propietario (ej: 3001234567):", parent=win)
            if tel:
                abrir_whatsapp(tel, texto_cierre_completo)

        ctk.CTkButton(btns, text="Imprimir", corner_radius=8, fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, font=("Segoe UI", 10, "bold"), command=imprimir).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ctk.CTkButton(btns, text="WhatsApp Dueño", corner_radius=8, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 10, "bold"), command=enviar_wa).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(5, 0))

    def enviar_resumen_whatsapp(self):
        if not self.turno_actual:
            return
        resumen = database.obtener_resumen_turno(self.turno_actual)
        texto = generar_texto_cierre_turno(self.app.config, resumen, incluir_utilidad=self._es_admin())
        tel = (self.app.config or {}).get("whatsapp_dueno", "").strip()
        if not tel:
            tel = simpledialog.askstring("WhatsApp", "Número de WhatsApp destino (ej: 3001234567):", parent=self.tab)
        if tel:
            abrir_whatsapp(tel, texto)

    def mostrar_historial_turnos(self):
        ok_admin, _ = self.app.solicitar_autorizacion_admin("Ver el historial y descuadres de turnos requiere ser Administrador.")
        if not ok_admin:
            return

        win = ctk.CTkToplevel(self.app.root)
        win.title("Historial de Turnos y Arqueos")
        win.geometry("860x480")
        win.configure(fg_color=T.CANVAS_BG)
        win.grab_set()

        ctk.CTkLabel(win, text="HISTORIAL DE TURNOS Y CIERRES DE CAJA", font=("Segoe UI", 13, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=14)

        frame_t = ctk.CTkFrame(win, fg_color="transparent")
        frame_t.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 10))

        cols = ("id", "cajero", "apertura", "cierre", "base", "esperado", "real", "diferencia", "estado")
        tbl = ttk.Treeview(frame_t, columns=cols, show="headings")
        hdrs = [
            ("Turno", 55), ("Cajero", 100), ("Apertura", 125), ("Cierre", 125),
            ("Base", 80), ("Esperado", 90), ("Contado", 90), ("Diferencia", 95), ("Estado", 70)
        ]
        for c, (t, w) in zip(cols, hdrs):
            tbl.heading(c, text=t)
            tbl.column(c, width=w, anchor=tk.CENTER if c != "cajero" else tk.W)

        tbl.tag_configure("faltante", background="#FEF2F2", foreground="#991B1B")
        tbl.tag_configure("cuadrado", background="#F8FAFC", foreground="#475569")

        scroll = ttk.Scrollbar(frame_t, orient=tk.VERTICAL, command=tbl.yview)
        tbl.configure(yscrollcommand=scroll.set)
        tbl.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        for t in database.obtener_historial_turnos(40):
            dif = float(t[7])
            tag = "faltante" if (t[8] == "Cerrado" and dif < -1) else ("cuadrado" if t[8] == "Cerrado" else "")
            dif_str = f"-${abs(dif):,.0f}" if dif < -1 else (f"+${dif:,.0f}" if dif > 1 else "$0")
            tbl.insert("", tk.END, values=(
                t[0], t[1], str(t[2])[:16], str(t[3] or "---")[:16],
                f"${t[4]:,.0f}", f"${t[5]:,.0f}", f"${t[6]:,.0f}", dif_str, t[8]
            ), tags=(tag,))

        def ver_detalle():
            sel = tbl.selection()
            if not sel:
                messagebox.showwarning("Atención", "Selecciona un turno.", parent=win)
                return
            tid = int(tbl.item(sel[0])["values"][0])
            resumen = database.obtener_resumen_turno(tid)
            self._mostrar_post_cierre(
                resumen,
                resumen["cierre_real"] if resumen["cierre_real"] is not None else 0,
                resumen["esperado_efectivo"],
                resumen["diferencia"] or 0,
                True,
            )

        ctk.CTkButton(win, text="Ver / Reenviar Cierre Seleccionado", fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=36, corner_radius=8, font=("Segoe UI", 10, "bold"), command=ver_detalle).pack(pady=(0, 14))

    def cargar_movimientos(self):
        for item in self.tabla.get_children():
            self.tabla.delete(item)
        if not self.turno_actual:
            return

        with database.sqlite3.connect(database.DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, fecha, tipo, COALESCE(metodo_pago, 'Efectivo'), monto, descripcion FROM movimientos_caja WHERE turno_id = ? ORDER BY fecha DESC, id DESC",
                (self.turno_actual,),
            )
            for mov in cursor.fetchall():
                tag = "egreso" if mov[2] == "Egreso" else "ingreso"
                signo = "-" if mov[2] == "Egreso" else "+"
                self.tabla.insert("", tk.END, values=(f"M{mov[0]}", str(mov[1])[:16], mov[2], mov[3], f"{signo}${mov[4]:,.0f}", mov[5]), tags=(tag,))

            cursor.execute(
                "SELECT id, fecha, metodo_pago, total, COALESCE(cliente_nombre, ''), COALESCE(mesa_nombre, '') FROM ventas WHERE turno_id = ? ORDER BY fecha DESC, id DESC",
                (self.turno_actual,),
            )
            for v in cursor.fetchall():
                extras = []
                if v[5]:
                    extras.append(v[5])
                if v[4]:
                    extras.append(v[4])
                suf = f" ({' - '.join(extras)})" if extras else ""
                self.tabla.insert("", tk.END, values=(f"V{v[0]}", str(v[1])[:16], "Venta", v[2], f"+${v[3]:,.0f}", f"Venta{suf}"), tags=("ingreso",))
