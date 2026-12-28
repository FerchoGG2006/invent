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
from utils.ui_components import crear_dialogo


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
            border_color=T.BORDER_SUBTLE, border_width=1, width=348, corner_radius=T.RADIUS_PANEL
        )
        frame_form.pack(side=tk.LEFT, fill=tk.Y, padx=(16, 8), pady=16)
        frame_form.pack_propagate(False)

        self.lbl_titulo_form = ctk.CTkLabel(frame_form, text="Nuevo proveedor", font=T.font(16, "bold"), text_color=T.TEXT_PRIMARY)
        self.lbl_titulo_form.pack(anchor=tk.W, padx=16, pady=(16, 6))

        grid_inputs = ctk.CTkFrame(frame_form, fg_color="transparent")
        grid_inputs.pack(fill=tk.X, padx=16, pady=4)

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
            ctk.CTkLabel(grid_inputs, text=label_text, font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, pady=(6, 2))
            entry = ctk.CTkEntry(
                grid_inputs, font=T.font(11), fg_color=T.SURFACE_BG,
                text_color=T.TEXT_PRIMARY, border_color=T.BORDER_STRONG, height=34, corner_radius=8
            )
            entry.pack(fill=tk.X, pady=1)
            self.inputs[key] = entry

        frame_btns_form = ctk.CTkFrame(frame_form, fg_color="transparent")
        frame_btns_form.pack(fill=tk.X, padx=16, pady=(16, 6))

        self.btn_guardar = ctk.CTkButton(frame_btns_form, text="Guardar Proveedor", font=T.font(12, "bold"), fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, command=self.guardar_proveedor)
        self.btn_guardar.pack(fill=tk.X, pady=(0, 6))

        self.btn_cancelar_edicion = ctk.CTkButton(frame_btns_form, text="Cancelar Edición", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=34, corner_radius=T.RADIUS_CONTROL, command=self.cancelar_edicion)
        self.btn_cancelar_edicion.pack(fill=tk.X)
        self.btn_cancelar_edicion.pack_forget()

        frame_grid = ctk.CTkFrame(self.tab, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
        frame_grid.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(8, 16), pady=16)

        hdr_p = ctk.CTkFrame(frame_grid, fg_color="transparent")
        hdr_p.pack(fill=tk.X, padx=16, pady=(14, 4))
        ctk.CTkLabel(hdr_p, text="Proveedores", font=T.font(20, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        frame_busca = ctk.CTkFrame(frame_grid, fg_color="transparent")
        frame_busca.pack(fill=tk.X, padx=16, pady=(6, 10))

        self.entry_buscar = ctk.CTkEntry(
            frame_busca, font=T.font(11), fg_color=T.SURFACE_BG,
            text_color=T.TEXT_PRIMARY, border_color=T.BORDER_STRONG, height=36, corner_radius=T.RADIUS_CONTROL,
            placeholder_text="Buscar proveedor, contacto o teléfono..."
        )
        self.entry_buscar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.entry_buscar.bind("<KeyRelease>", lambda e: self.cargar_datos(self.entry_buscar.get()))

        ctk.CTkButton(frame_busca, text="Eliminar", font=T.font(10, "bold"), fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT, height=36, width=74, corner_radius=T.RADIUS_CONTROL, command=self.eliminar_proveedor).pack(side=tk.RIGHT, padx=2)
        ctk.CTkButton(frame_busca, text="Editar", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=36, width=64, corner_radius=T.RADIUS_CONTROL, command=self.editar_proveedor).pack(side=tk.RIGHT, padx=2)
        ctk.CTkButton(frame_busca, text="+ Compra", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_STRONG, border_width=1, text_color=T.TEXT_PRIMARY, height=36, width=88, corner_radius=T.RADIUS_CONTROL, command=self.registrar_compra).pack(side=tk.RIGHT, padx=2)
        ctk.CTkButton(frame_busca, text="Historial", font=T.font(10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, height=36, width=78, corner_radius=T.RADIUS_CONTROL, command=self.mostrar_historial_compras).pack(side=tk.RIGHT, padx=2)

        frame_tabla = ctk.CTkFrame(frame_grid, fg_color="transparent")
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 16))

        columnas = ("id", "nombre", "contacto", "telefono", "email", "direccion")
        self.tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings")
        headers = [("ID", 38), ("Nombre", 150), ("Contacto", 110), ("Teléfono", 96), ("Email", 140), ("Dirección", 130)]
        for col, (texto, ancho) in zip(columnas, headers):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, minwidth=36, anchor=tk.CENTER if col == "id" else tk.W)

        scroll_y = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=self.tabla.yview)
        scroll_x = ttk.Scrollbar(frame_tabla, orient=tk.HORIZONTAL, command=self.tabla.xview)
        self.tabla.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)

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
        self.lbl_titulo_form.configure(text="Nuevo proveedor")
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
        self.lbl_titulo_form.configure(text="Editar proveedor")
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

        win_compra = crear_dialogo(self.app.root, f"Ingresar Compra — {prov_nombre}", 480, 540)

        hdr = ctk.CTkFrame(win_compra, fg_color=T.COAL, corner_radius=0, height=52)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        ctk.CTkLabel(hdr, text=f"COMPRA A: {prov_nombre.upper()}", font=T.font(12, "bold"), text_color=T.GOLD).pack(pady=14)

        frame_campos = ctk.CTkFrame(win_compra, fg_color="transparent")
        frame_campos.pack(fill=tk.BOTH, expand=True, padx=24, pady=10)

        ctk.CTkLabel(frame_campos, text="Producto:", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, pady=(4, 2))
        combo_prod = ctk.CTkComboBox(
            frame_campos, values=[f"{p[0]} - {p[2]}" for p in productos], state="readonly",
            font=T.font(10), height=36, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY
        )
        combo_prod.pack(fill=tk.X)
        combo_prod.set("Seleccionar producto...")

        ctk.CTkLabel(frame_campos, text="Presentación de Compra (Atajos):", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, pady=(10, 3))
        frame_pres = ctk.CTkFrame(frame_campos, fg_color="transparent")
        frame_pres.pack(fill=tk.X)

        grid_cant = ctk.CTkFrame(frame_campos, fg_color="transparent")
        grid_cant.pack(fill=tk.X, pady=(8, 4))
        grid_cant.columnconfigure(0, weight=1)
        grid_cant.columnconfigure(1, weight=1)

        c1 = ctk.CTkFrame(grid_cant, fg_color="transparent")
        c1.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        ctk.CTkLabel(c1, text="Cant. Paquetes/Canastas:", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W)
        ent_paquetes = ctk.CTkEntry(c1, height=34, justify="center", fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        ent_paquetes.pack(fill=tk.X)
        ent_paquetes.insert(0, "1")

        c2 = ctk.CTkFrame(grid_cant, fg_color="transparent")
        c2.grid(row=0, column=1, sticky="ew", padx=(5, 0))
        ctk.CTkLabel(c2, text="Unidades por Paquete:", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W)
        ent_uds_paq = ctk.CTkEntry(c2, height=34, justify="center", fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        ent_uds_paq.pack(fill=tk.X)
        ent_uds_paq.insert(0, "1")

        ctk.CTkLabel(frame_campos, text="Valor TOTAL pagado por esta compra ($):", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, pady=(8, 2))
        ent_total_pagado = ctk.CTkEntry(frame_campos, font=T.font(12, "bold"), height=38, placeholder_text="Ej: 84000 (por 1 canasta x30)", fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        ent_total_pagado.pack(fill=tk.X)

        lbl_calculo = ctk.CTkLabel(frame_campos, text="Ingresarán: 1 ud  |  Costo unitario: $0", font=T.font(11, "bold"), text_color=T.SUCCESS_TEXT)
        lbl_calculo.pack(pady=(8, 6))

        ctk.CTkLabel(frame_campos, text="Factura / Nota (Opcional):", font=T.font(10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, pady=(4, 2))
        ent_nota = ctk.CTkEntry(frame_campos, height=34, placeholder_text="Ej: Factura Bavaria #4501", fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY)
        ent_nota.pack(fill=tk.X)

        def recalcular(_e=None):
            try:
                paq = max(1, int(ent_paquetes.get() or 1))
                uds = max(1, int(ent_uds_paq.get() or 1))
                tot_u = paq * uds
                pagado = float((ent_total_pagado.get() or "0").replace(",", "").replace("$", ""))
                c_unit = pagado / tot_u if tot_u > 0 else 0
                lbl_calculo.configure(text=f"Ingresarán: {tot_u} uds  |  Costo unitario: {T.fmt_cop(c_unit)}")
            except ValueError:
                lbl_calculo.configure(text="Verifica los números ingresados")

        def set_unidades(u):
            ent_uds_paq.delete(0, tk.END)
            ent_uds_paq.insert(0, str(u))
            recalcular()

        for lbl, u in [("Unidad (x1)", 1), ("Six-Pack (x6)", 6), ("Paca (x24)", 24), ("Canasta (x30)", 30)]:
            ctk.CTkButton(
                frame_pres, text=lbl, height=28, font=T.font(9, "bold"),
                fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER,
                border_color=T.BORDER_SUBTLE, border_width=1,
                text_color=T.TEXT_PRIMARY, command=lambda x=u: set_unidades(x)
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
                messagebox.showinfo("Compra Registrada", f"{msg}\n\n+{cant_total} unidades | Nuevo costo unit.: {T.fmt_cop(costo_unitario)}", parent=win_compra)
                if hasattr(self.app, "inventario_controller"):
                    self.app.inventario_controller.cargar_datos(self.app.inventario_controller.entry_buscar.get())
                win_compra._cerrar_seguro()
            else:
                messagebox.showerror("Error", msg, parent=win_compra)

        ctk.CTkButton(win_compra, text="Confirmar Ingreso a Inventario", font=T.font(12, "bold"), fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, command=confirmar).pack(fill=tk.X, padx=24, pady=14)

    def mostrar_historial_compras(self):
        win_hist = crear_dialogo(self.app.root, "Historial de Compras a Proveedores", 740, 490, resizable=True)

        ctk.CTkLabel(win_hist, text="Historial de compras a proveedores", font=T.font(15, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=(14, 4))
        ctk.CTkLabel(win_hist, text="Doble clic en una compra para ver los productos ingresados.", font=T.font(10, "italic"), text_color=T.TEXT_MUTED).pack(pady=(0, 8))

        frame_tabla = ctk.CTkFrame(win_hist, fg_color="transparent")
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 14))

        columnas = ("id", "fecha", "proveedor", "total", "notas", "usuario")
        tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings", height=13)
        headers = [("ID", 46), ("Fecha / Hora", 136), ("Proveedor", 165), ("Total", 104), ("Notas", 150), ("Usuario", 88)]
        for col, (texto, ancho) in zip(columnas, headers):
            tabla.heading(col, text=texto)
            anc = tk.E if col == "total" else (tk.CENTER if col in ("id", "usuario") else tk.W)
            tabla.column(col, width=ancho, anchor=anc)

        scroll = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=tabla.yview)
        tabla.configure(yscrollcommand=scroll.set)
        tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        for mov in database.obtener_historial_compras():
            tabla.insert("", tk.END, values=(mov[0], str(mov[2])[:16], mov[1], T.fmt_cop(mov[3]), mov[4], mov[5]))

        def ver_detalle(_event=None):
            sel = tabla.selection()
            if not sel:
                return
            cid = int(tabla.item(sel[0])["values"][0])
            detalles = database.obtener_detalle_compra(cid)
            if not detalles:
                messagebox.showinfo("Detalle", "Sin detalle de productos.", parent=win_hist)
                return
            lineas = [f"• {d[0]}: {d[1]} uds x {T.fmt_cop(d[2])} = {T.fmt_cop(d[3])}" for d in detalles]
            messagebox.showinfo(f"Detalle Compra #{cid}", "\n".join(lineas), parent=win_hist)

        tabla.bind("<Double-1>", ver_detalle)
