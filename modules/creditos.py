"""
Módulo de Cuentas por Cobrar (Fiados) con abonos multimétodo (Efectivo, Nequi, Daviplata),
historial de abonos y recordatorio de cobro por WhatsApp.
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import customtkinter as ctk
import database
from utils.tickets import abrir_whatsapp


class CreditosTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_creditos
        self.cuentas_cache = []
        self.construir_tab()
        self.cargar_datos()

    def construir_tab(self):
        frame_controles = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_controles.pack(fill=tk.X, padx=15, pady=(12, 8))

        ctk.CTkLabel(frame_controles, text="📓 CUENTAS POR COBRAR (FIADOS)", font=("Segoe UI", 15, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(side=tk.LEFT)

        self.lbl_total_cartera = ctk.CTkLabel(frame_controles, text="Por cobrar: $0", font=("Segoe UI", 13, "bold"), text_color="#EF4444")
        self.lbl_total_cartera.pack(side=tk.LEFT, padx=20)

        self.btn_recargar = ctk.CTkButton(frame_controles, text="🔄 Recargar", width=95, command=self.cargar_datos)
        self.btn_recargar.pack(side=tk.RIGHT, padx=(6, 0))

        self.entry_buscar = ctk.CTkEntry(frame_controles, width=220, placeholder_text="Buscar cliente...")
        self.entry_buscar.pack(side=tk.RIGHT, padx=6)
        self.entry_buscar.bind("<KeyRelease>", lambda e: self._filtrar_tabla())

        frame_tabla = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        columnas = ("id", "cliente", "telefono", "monto", "saldo", "estado", "fecha", "notas")
        self.tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings")

        headers = [
            ("ID", 40), ("Cliente", 180), ("Teléfono", 110), ("Monto Original", 110),
            ("Saldo Pendiente", 115), ("Estado", 90), ("Fecha", 130), ("Detalle", 140)
        ]
        for col, (texto, ancho) in zip(columnas, headers):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, anchor=tk.CENTER if col not in ("cliente", "notas") else tk.W)

        self.tabla.tag_configure("pendiente", background="#FEF2F2", foreground="#991B1B")
        self.tabla.tag_configure("pagado", background="#F0FDF4", foreground="#166534")

        scrollbar = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scrollbar.set)
        self.tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        frame_acciones = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_acciones.pack(fill=tk.X, padx=15, pady=12)

        ctk.CTkButton(
            frame_acciones, text="📜 Ver Historial de Abonos", fg_color="#6366F1", hover_color="#4F46E5",
            text_color="#FFFFFF", font=("Segoe UI", 11, "bold"), command=self.ver_historial_abonos
        ).pack(side=tk.LEFT, padx=(0, 8))

        ctk.CTkButton(
            frame_acciones, text="📱 Cobrar por WhatsApp", fg_color="#16A34A", hover_color="#15803D",
            text_color="#FFFFFF", font=("Segoe UI", 11, "bold"), command=self.cobrar_whatsapp
        ).pack(side=tk.LEFT, padx=4)

        ctk.CTkButton(
            frame_acciones, text="💰 Registrar Abono", fg_color="#10B981", hover_color="#059669",
            text_color="#FFFFFF", font=("Segoe UI", 12, "bold"), height=36, command=self.registrar_abono
        ).pack(side=tk.RIGHT, padx=5)

    def cargar_datos(self):
        self.cuentas_cache = database.obtener_cuentas_cobrar()
        total_pendiente = sum(float(c[3]) for c in self.cuentas_cache if c[4] == "Pendiente")
        self.lbl_total_cartera.configure(text=f"Por cobrar: ${total_pendiente:,.0f}")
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
                c[0], c[1], c[6] or "---", f"${c[2]:,.0f}", f"${c[3]:,.0f}", c[4], str(c[5])[:16], c[7] or ""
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

        win = ctk.CTkToplevel(self.app.root)
        win.title(f"Abono - {cliente}")
        win.geometry("380x300")
        win.configure(fg_color=("#F8FAFC", "#0F172A"))
        win.grab_set()
        win.update_idletasks()
        win.geometry(f"+{(win.winfo_screenwidth() // 2) - 190}+{(win.winfo_screenheight() // 2) - 150}")

        ctk.CTkLabel(win, text=f"💰 Abono de {cliente}", font=("Segoe UI", 13, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(pady=(16, 4))
        ctk.CTkLabel(win, text=f"Saldo pendiente: ${saldo_actual:,.0f}", font=("Segoe UI", 11, "bold"), text_color="#EF4444").pack(pady=(0, 12))

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill=tk.X, padx=26)

        ctk.CTkLabel(body, text="Monto a abonar ($):", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W)
        row_m = ctk.CTkFrame(body, fg_color="transparent")
        row_m.pack(fill=tk.X, pady=(2, 10))
        ent_monto = ctk.CTkEntry(row_m, font=("Segoe UI", 12, "bold"), height=34)
        ent_monto.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ent_monto.insert(0, f"{saldo_actual:.0f}")
        ctk.CTkButton(row_m, text="Total", width=65, height=34, fg_color="#4F46E5", command=lambda: (ent_monto.delete(0, tk.END), ent_monto.insert(0, f"{saldo_actual:.0f}"))).pack(side=tk.RIGHT)

        ctk.CTkLabel(body, text="Medio de Pago:", font=("Segoe UI", 10, "bold"), text_color=("#475569", "#CBD5E1")).pack(anchor=tk.W)
        combo_mp = ctk.CTkComboBox(body, values=database.METODOS_PAGO_INDIVIDUALES, height=34)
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
                messagebox.showinfo("Abono Registrado", f"{msg}\nNuevo saldo: ${nuevo_saldo:,.0f}", parent=win)
                win.destroy()
                self.cargar_datos()
            else:
                messagebox.showerror("Error", msg, parent=win)

        ctk.CTkButton(body, text="Confirmar Abono", height=38, fg_color="#10B981", hover_color="#059669", text_color="#FFFFFF", font=("Segoe UI", 11, "bold"), command=confirmar).pack(fill=tk.X)

    def ver_historial_abonos(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona una cuenta primero.")
            return
        vals = self.tabla.item(seleccion[0])["values"]
        cuenta_id, cliente = int(vals[0]), vals[1]
        abonos = database.obtener_abonos_cuenta(cuenta_id)

        win = ctk.CTkToplevel(self.app.root)
        win.title(f"Historial de Abonos - {cliente}")
        win.geometry("460x340")
        win.configure(fg_color=("#F8FAFC", "#0F172A"))
        win.grab_set()

        ctk.CTkLabel(win, text=f"📜 Abonos de {cliente} (Cuenta #{cuenta_id})", font=("Segoe UI", 12, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(pady=12)
        tbl = ttk.Treeview(win, columns=("id", "fecha", "monto", "metodo"), show="headings")
        for col, txt, w in [("id", "#", 45), ("fecha", "Fecha", 140), ("monto", "Monto", 100), ("metodo", "Medio", 110)]:
            tbl.heading(col, text=txt)
            tbl.column(col, width=w, anchor=tk.CENTER)
        tbl.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 14))

        for ab in abonos:
            tbl.insert("", tk.END, values=(ab[0], str(ab[1])[:16], f"${ab[2]:,.0f}", ab[3]))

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
            f"Hola {cliente} 👋, te saludamos de *{negocio}*.\n"
            f"Te recordamos amablemente que tienes un saldo pendiente de *{saldo}* en tu cuenta.\n"
            f"Puedes cancelar en efectivo, Nequi o Daviplata. ¡Muchas gracias!"
        )
        abrir_whatsapp(tel, mensaje)
