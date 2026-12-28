"""
Módulo de Proveedores y Compras adaptado a Estancos y Resto-bares:
- Registro de compras por Unidad, Six-Pack (x6), Paca (x24) o Canasta (x30)
  con cálculo automático de total de unidades y costo unitario
- Historial de compras corregido (tabla 'compras') con visor de detalle de ítems
"""
import tkinter as tk
from tkinter import ttk, messagebox
import customtkinter as ctk
import database
from utils import theme as T


class ProveedoresTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_proveedores
        self.inputs = {}
        self.editando_id = None
        self.construir_tab()

    def construir_tab(self):
        frame_form = ctk.CTkFrame(
            self.tab, fg_color=T.SURFACE_BG,
            border_color=T.BORDER_SUBTLE, border_width=1, width=340, corner_radius=12
        )
        frame_form.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 8), pady=10)
        frame_form.pack_propagate(False)

        self.lbl_titulo_form = ctk.CTkLabel(frame_form, text="NUEVO PROVEEDOR", font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY)
        self.lbl_titulo_form.pack(pady=(15, 5))

        grid_inputs = ctk.CTkFrame(frame_form, fg_color="transparent")
        grid_inputs.pack(fill=tk.X, padx=15, pady=5)

        campos = [
            ("Empresa / Distribuidor *", "nombre"),
            ("Contacto / Vendedor", "contacto"),
            ("Teléfono / WhatsApp", "telefono"),
            ("Email", "email"),
            ("Dirección", "direccion"),
            ("Notas (Días de entrega, etc.)", "notas"),
        ]

        self.inputs = {}
        for label_text, key in campos:
            ctk.CTkLabel(grid_inputs, text=label_text, font=("Segoe UI", 10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, pady=(5, 1))
            entry = ctk.CTkEntry(
                grid_inputs, font=("Segoe UI", 10), fg_color=T.SURFACE_SUBTLE,
                text_color=T.TEXT_PRIMARY, border_color=T.BORDER_STRONG, height=30, corner_radius=7
            )
            entry.pack(fill=tk.X, pady=1)
            self.inputs[key] = entry

        frame_btns_form = ctk.CTkFrame(frame_form, fg_color="transparent")
        frame_btns_form.pack(fill=tk.X, padx=20, pady=(15, 5))

        self.btn_guardar = ctk.CTkButton(frame_btns_form, text="Guardar Proveedor", font=("Segoe UI", 11, "bold"), fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=38, corner_radius=9, command=self.guardar_proveedor)
        self.btn_guardar.pack(fill=tk.X, pady=(0, 5))

        self.btn_cancelar_edicion = ctk.CTkButton(frame_btns_form, text="Cancelar Edición", font=("Segoe UI", 10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, height=30, corner_radius=8, command=self.cancelar_edicion)
        self.btn_cancelar_edicion.pack(fill=tk.X)
        self.btn_cancelar_edicion.pack_forget()

        frame_grid = ctk.CTkFrame(self.tab, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
        frame_grid.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(4, 10), pady=10)

        frame_busca = ctk.CTkFrame(frame_grid, fg_color="transparent")
        frame_busca.pack(fill=tk.X, padx=14, pady=(12, 8))
        ctk.CTkLabel(frame_busca, text="Buscar:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT, padx=(2, 8))

        self.entry_buscar = ctk.CTkEntry(
            frame_busca, font=("Segoe UI", 10), fg_color=T.SURFACE_SUBTLE,
            text_color=T.TEXT_PRIMARY, border_color=T.BORDER_STRONG, height=32, corner_radius=8
        )
        self.entry_buscar.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.entry_buscar.bind("<KeyRelease>", lambda e: self.cargar_datos(self.entry_buscar.get()))

        ctk.CTkButton(frame_busca, text="Eliminar", font=("Segoe UI", 10, "bold"), fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT, height=32, width=78, corner_radius=8, command=self.eliminar_proveedor).pack(side=tk.RIGHT, padx=3)
        ctk.CTkButton(frame_busca, text="Editar", font=("Segoe UI", 10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, height=32, width=70, corner_radius=8, command=self.editar_proveedor).pack(side=tk.RIGHT, padx=3)
        ctk.CTkButton(frame_busca, text="Ingresar Compra", font=("Segoe UI", 10, "bold"), fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, height=32, width=124, corner_radius=8, command=self.registrar_compra).pack(side=tk.RIGHT, padx=3)
        ctk.CTkButton(frame_busca, text="Historial Compras", font=("Segoe UI", 10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, height=32, width=126, corner_radius=8, command=self.mostrar_historial_compras).pack(side=tk.RIGHT, padx=3)

        frame_tabla = ctk.CTkFrame(frame_grid, fg_color="transparent")
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 14))

        columnas = ("id", "nombre", "contacto", "telefono", "email", "direccion")
        self.tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings")
        headers = [("ID", 40), ("Nombre", 160), ("Contacto", 120), ("Teléfono", 100), ("Email", 140), ("Dirección", 140)]
        for col, (texto, ancho) in zip(columnas, headers):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, anchor=tk.CENTER if col == "id" else tk.W)
        self.tabla.pack(fill=tk.BOTH, expand=True)

        self.tabla.bind("<Double-1>", lambda e: self.editar_proveedor())
        self.cargar_datos()

        for entry in self.inputs.values():
            entry.bind("<Return>", lambda e: self.guardar_proveedor())

    def cargar_datos(self, filtro=""):
        for item in self.tabla.get_children():
            self.tabla.delete(item)
        for p in database.obtener_proveedores(filtro):
            self.tabla.insert("", tk.END, values=(p[0], p[1], p[2] or "", p[3] or "", p[4] or "", p[5] or ""))

    def limpiar_formulario(self):
        for entry in self.inputs.values():
            entry.delete(0, tk.END)
        self.editando_id = None
        self.lbl_titulo_form.configure(text="NUEVO PROVEEDOR")
        self.btn_guardar.configure(text="Guardar Proveedor")
        self.btn_cancelar_edicion.pack_forget()

    def cancelar_edicion(self):
        self.limpiar_formulario()

    def guardar_proveedor(self):
        nombre = self.inputs["nombre"].get().strip()
        if not nombre:
            messagebox.showwarning("Atención", "El nombre es obligatorio.")
            return
        datos = tuple(self.inputs[k].get().strip() for k in ("contacto", "telefono", "email", "direccion", "notas"))
        if self.editando_id:
            exito, msg = database.actualizar_proveedor(self.editando_id, nombre, *datos)
        else:
            exito, msg = database.insertar_proveedor(nombre, *datos)

        if exito:
            self.limpiar_formulario()
            self.cargar_datos(self.entry_buscar.get())
            if hasattr(self.app, 'inventario_controller'):
                self.app.inventario_controller.actualizar_combos()
        else:
            messagebox.showerror("Error", msg)

    def editar_proveedor(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un proveedor para editar.")
            return
        prov_id = int(self.tabla.item(seleccion[0])["values"][0])
        proveedor_data = next((p for p in database.obtener_proveedores() if p[0] == prov_id), None)
        if not proveedor_data:
            return
        self.limpiar_formulario()
        self.editando_id = prov_id
        for key, val in zip(("nombre", "contacto", "telefono", "email", "direccion", "notas"), proveedor_data[1:7]):
            self.inputs[key].insert(0, val or "")
        self.lbl_titulo_form.configure(text="EDITAR PROVEEDOR")
        self.btn_guardar.configure(text="Actualizar Proveedor")
        self.btn_cancelar_edicion.pack(fill=tk.X)

    def eliminar_proveedor(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un proveedor para eliminar.")
            return
        prov_id = int(self.tabla.item(seleccion[0])["values"][0])
        prov_nombre = self.tabla.item(seleccion[0])["values"][1]
        if messagebox.askyesno("Eliminar Proveedor", f"¿Eliminar al proveedor '{prov_nombre}'?"):
            exito, msg = database.eliminar_proveedor(prov_id)
            if exito:
                self.limpiar_formulario()
                self.cargar_datos(self.entry_buscar.get())
                if hasattr(self.app, 'inventario_controller'):
                    self.app.inventario_controller.actualizar_combos()
            else:
                messagebox.showerror("Error", msg)

    def registrar_compra(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un proveedor para registrar su compra.")
            return
        prov_id = int(self.tabla.item(seleccion[0])["values"][0])
        prov_nombre = self.tabla.item(seleccion[0])["values"][1]

        productos = [p for p in database.obtener_productos() if not (p[10] if len(p) > 10 else 0)]
        if not productos:
            messagebox.showinfo("Sin Productos", "No hay productos registrados. Primero registra productos en el Inventario.")
            return

        win_compra = ctk.CTkToplevel(self.app.root)
        win_compra.title(f"Ingresar Compra - {prov_nombre}")
        win_compra.geometry("460x510")
        win_compra.configure(fg_color=("#F8FAFC", "#0F172A"))
        win_compra.grab_set()
        win_compra.resizable(False, False)
        win_compra.update_idletasks()
        win_compra.geometry(f"+{(win_compra.winfo_screenwidth() // 2) - 230}+{(win_compra.winfo_screenheight() // 2) - 255}")

        ctk.CTkLabel(win_compra, text=f"📦 COMPRA A: {prov_nombre.upper()}", font=("Segoe UI", 13, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(pady=(14, 8))

        frame_campos = ctk.CTkFrame(win_compra, fg_color="transparent")
        frame_campos.pack(fill=tk.BOTH, expand=True, padx=24, pady=4)

        ctk.CTkLabel(frame_campos, text="Producto:", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(4, 2))
        combo_prod = ctk.CTkComboBox(frame_campos, values=[f"{p[0]} - {p[2]}" for p in productos], state="readonly", font=("Segoe UI", 10), height=32)
        combo_prod.pack(fill=tk.X)
        combo_prod.set("Seleccionar producto...")

        # Botones rápidos de presentación de compra (Estanco / Licorera)
        ctk.CTkLabel(frame_campos, text="Presentación de Compra (Atajos):", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(10, 3))
        frame_pres = ctk.CTkFrame(frame_campos, fg_color="transparent")
        frame_pres.pack(fill=tk.X)

        grid_cant = ctk.CTkFrame(frame_campos, fg_color="transparent")
        grid_cant.pack(fill=tk.X, pady=(8, 4))
        grid_cant.columnconfigure(0, weight=1)
        grid_cant.columnconfigure(1, weight=1)

        c1 = ctk.CTkFrame(grid_cant, fg_color="transparent"); c1.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        ctk.CTkLabel(c1, text="Cant. Paquetes/Canastas:", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
        ent_paquetes = ctk.CTkEntry(c1, height=32, justify="center")
        ent_paquetes.pack(fill=tk.X)
        ent_paquetes.insert(0, "1")

        c2 = ctk.CTkFrame(grid_cant, fg_color="transparent"); c2.grid(row=0, column=1, sticky="ew", padx=(5, 0))
        ctk.CTkLabel(c2, text="Unidades por Paquete:", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W)
        ent_uds_paq = ctk.CTkEntry(c2, height=32, justify="center")
        ent_uds_paq.pack(fill=tk.X)
        ent_uds_paq.insert(0, "1")

        ctk.CTkLabel(frame_campos, text="Valor TOTAL pagado por esta compra ($):", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(8, 2))
        ent_total_pagado = ctk.CTkEntry(frame_campos, font=("Segoe UI", 12, "bold"), height=34, placeholder_text="Ej: 84000 (por 1 canasta x30)")
        ent_total_pagado.pack(fill=tk.X)

        lbl_calculo = ctk.CTkLabel(frame_campos, text="Ingresarán: 1 ud  |  Costo unitario: $0", font=("Segoe UI", 11, "bold"), text_color="#10B981")
        lbl_calculo.pack(pady=(8, 6))

        ctk.CTkLabel(frame_campos, text="Factura / Nota (Opcional):", font=("Segoe UI", 10, "bold"), text_color=("#64748B", "#94A3B8")).pack(anchor=tk.W, pady=(4, 2))
        ent_nota = ctk.CTkEntry(frame_campos, height=30, placeholder_text="Ej: Factura Bavaria #4501")
        ent_nota.pack(fill=tk.X)

        def recalcular(_e=None):
            try:
                paq = max(1, int(ent_paquetes.get() or 1))
                uds = max(1, int(ent_uds_paq.get() or 1))
                tot_u = paq * uds
                pagado = float((ent_total_pagado.get() or "0").replace(",", "").replace("$", ""))
                c_unit = pagado / tot_u if tot_u > 0 else 0
                lbl_calculo.configure(text=f"Ingresarán: {tot_u} uds  |  Costo unitario: ${c_unit:,.0f}")
            except ValueError:
                lbl_calculo.configure(text="Verifica los números ingresados")

        def set_unidades(u):
            ent_uds_paq.delete(0, tk.END)
            ent_uds_paq.insert(0, str(u))
            recalcular()

        for lbl, u in [("Unidad (x1)", 1), ("Six-Pack (x6)", 6), ("Paca (x24)", 24), ("Canasta (x30)", 30)]:
            ctk.CTkButton(
                frame_pres, text=lbl, height=26, font=("Segoe UI", 9, "bold"),
                fg_color=("#E2E8F0", "#334155"), hover_color=("#CBD5E1", "#475569"),
                text_color=("#0F172A", "#F8FAFC"), command=lambda x=u: set_unidades(x)
            ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

        for e in (ent_paquetes, ent_uds_paq, ent_total_pagado):
            e.bind("<KeyRelease>", recalcular)

        def confirmar():
            sel = combo_prod.get()
            if not sel or "Seleccionar" in sel:
                messagebox.showwarning("Atención", "Selecciona un producto.", parent=win_compra)
                return
            try:
                paq = int(ent_paquetes.get())
                uds = int(ent_uds_paq.get())
                total_pagado = float(ent_total_pagado.get().replace(",", "").replace("$", ""))
                if paq <= 0 or uds <= 0 or total_pagado <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Error", "Verifica cantidades y valor pagado.", parent=win_compra)
                return

            cant_total = paq * uds
            costo_unitario = total_pagado / cant_total
            p_id = int(sel.split(" - ")[0])
            nota = ent_nota.get().strip() or (f"{paq}x{uds} uds" if uds > 1 else "Compra rápida")
            usuario_id = self.app.current_user["id"] if getattr(self.app, "current_user", None) else 1

            exito, msg = database.registrar_compra(prov_id, usuario_id, total_pagado, nota, [{"id": p_id, "cantidad": cant_total, "precio_unitario": costo_unitario}])
            if exito:
                messagebox.showinfo("Compra Registrada", f"{msg}\n\n+{cant_total} unidades | Nuevo costo unit.: ${costo_unitario:,.0f}", parent=win_compra)
                if hasattr(self.app, "inventario_controller"):
                    self.app.inventario_controller.cargar_datos(self.app.inventario_controller.entry_buscar.get())
                win_compra.destroy()
            else:
                messagebox.showerror("Error", msg, parent=win_compra)

        ctk.CTkButton(win_compra, text="Confirmar Ingreso a Inventario", font=("Segoe UI", 11, "bold"), fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=40, corner_radius=9, command=confirmar).pack(fill=tk.X, padx=24, pady=14)

    def mostrar_historial_compras(self):
        win_hist = ctk.CTkToplevel(self.app.root)
        win_hist.title("Historial de Compras a Proveedores")
        win_hist.geometry("720x480")
        win_hist.configure(fg_color=("#F8FAFC", "#0F172A"))
        win_hist.grab_set()

        ctk.CTkLabel(win_hist, text="📜 HISTORIAL DE COMPRAS A PROVEEDORES", font=("Segoe UI", 13, "bold"), text_color=("#0F172A", "#F8FAFC")).pack(pady=(14, 4))
        ctk.CTkLabel(win_hist, text="Doble clic en una compra para ver los productos ingresados.", font=("Segoe UI", 10, "italic"), text_color=("#64748B", "#94A3B8")).pack(pady=(0, 8))

        frame_tabla = ctk.CTkFrame(win_hist, fg_color="transparent")
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 14))

        columnas = ("id", "fecha", "proveedor", "total", "notas", "usuario")
        tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings", height=13)
        headers = [("ID", 45), ("Fecha / Hora", 135), ("Proveedor", 160), ("Total ($)", 100), ("Notas", 150), ("Usuario", 85)]
        for col, (texto, ancho) in zip(columnas, headers):
            tabla.heading(col, text=texto)
            tabla.column(col, width=ancho, anchor=tk.CENTER if col in ("id", "total", "usuario") else tk.W)

        scroll = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=tabla.yview)
        tabla.configure(yscrollcommand=scroll.set)
        tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        for mov in database.obtener_historial_compras():
            # (id, proveedor_nombre, fecha, total, notas, usuario)
            tabla.insert("", tk.END, values=(mov[0], str(mov[2])[:16], mov[1], f"${mov[3]:,.0f}", mov[4], mov[5]))

        def ver_detalle(_event=None):
            sel = tabla.selection()
            if not sel:
                return
            cid = int(tabla.item(sel[0])["values"][0])
            detalles = database.obtener_detalle_compra(cid)
            if not detalles:
                messagebox.showinfo("Detalle", "Sin detalle de productos.", parent=win_hist)
                return
            lineas = [f"• {d[0]}: {d[1]} uds x ${d[2]:,.0f} = ${d[3]:,.0f}" for d in detalles]
            messagebox.showinfo(f"Detalle Compra #{cid}", "\n".join(lineas), parent=win_hist)

        tabla.bind("<Double-1>", ver_detalle)
