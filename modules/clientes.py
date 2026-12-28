import tkinter as tk
from tkinter import ttk, messagebox
import customtkinter as ctk
import database
from utils import theme as T
from utils.ui_components import crear_dialogo


class ClientesTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_clientes
        self.construir_tab()
        self.cargar_datos()

    def construir_tab(self):
        frame_controles = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_controles.pack(fill=tk.X, padx=15, pady=10)

        ctk.CTkLabel(frame_controles, text="GESTIÓN DE CLIENTES", font=T.font(16, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        btn_nuevo = ctk.CTkButton(
            frame_controles, text="+ Nuevo Cliente",
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT,
            height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"),
            command=self.modal_nuevo_cliente,
        )
        btn_nuevo.pack(side=tk.RIGHT, padx=5)

        self.entry_buscar = ctk.CTkEntry(
            frame_controles, placeholder_text="Buscar cliente por nombre o teléfono...",
            placeholder_text_color=T.TEXT_MUTED, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG,
            text_color=T.TEXT_PRIMARY, height=38, corner_radius=T.RADIUS_CONTROL, width=250, font=T.font(11),
        )
        self.entry_buscar.pack(side=tk.RIGHT, padx=10)
        self.entry_buscar.bind("<KeyRelease>", self.buscar_clientes)

        frame_tabla = ctk.CTkFrame(self.tab, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        columnas = ("id", "nombre", "telefono", "email", "puntos", "registro")
        self.tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings")

        headers = [("ID", 40), ("Nombre", 200), ("Teléfono", 120), ("Email", 180), ("Puntos", 80), ("Registro", 120)]
        for col, (texto, ancho) in zip(columnas, headers):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, anchor=tk.CENTER if col != "nombre" else tk.W)

        scrollbar = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscroll=scrollbar.set)

        self.tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0), pady=10)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 10), pady=10)

        frame_acciones = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_acciones.pack(fill=tk.X, padx=15, pady=10)

        btn_eliminar = ctk.CTkButton(
            frame_acciones, text="Eliminar",
            fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER,
            border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT,
            height=38, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"),
            command=self.eliminar_cliente,
        )
        btn_eliminar.pack(side=tk.RIGHT)

    def cargar_datos(self):
        for item in self.tabla.get_children():
            self.tabla.delete(item)

        with database.sqlite3.connect(database.DB_NAME) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT id, nombre, telefono, email, identificacion, fecha_registro FROM clientes ORDER BY nombre ASC")
                clientes = cursor.fetchall()
                for c in clientes:
                    self.tabla.insert("", tk.END, values=(c[0], c[1], c[2] or "N/A", c[3] or "N/A", "0", c[5][:10] if c[5] else "N/A"))
            except Exception as e:
                print(f"Error cargando clientes: {e}")

    def buscar_clientes(self, event=None):
        filtro = self.entry_buscar.get().lower()
        for item in self.tabla.get_children():
            self.tabla.delete(item)

        with database.sqlite3.connect(database.DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, nombre, telefono, email, identificacion, fecha_registro FROM clientes WHERE LOWER(nombre) LIKE ? OR telefono LIKE ? ORDER BY nombre ASC", (f"%{filtro}%", f"%{filtro}%"))
            clientes = cursor.fetchall()
            for c in clientes:
                self.tabla.insert("", tk.END, values=(c[0], c[1], c[2] or "N/A", c[3] or "N/A", "0", c[5][:10] if c[5] else "N/A"))

    def modal_nuevo_cliente(self):
        win = crear_dialogo(self.app.root, "Nuevo Cliente", width=410, height=380)

        ctk.CTkLabel(win, text="Datos del Cliente", font=T.font(13, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=(15, 10))

        frame_form = ctk.CTkFrame(win, fg_color="transparent")
        frame_form.pack(fill=tk.BOTH, expand=True, padx=20)

        def _campo(lbl):
            ctk.CTkLabel(frame_form, text=lbl, font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, pady=(5, 2))
            e = ctk.CTkEntry(frame_form, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY, font=T.font(11))
            e.pack(fill=tk.X, pady=(0, 4))
            return e

        entry_nombre = _campo("Nombre completo:")
        entry_tel = _campo("Teléfono:")
        entry_email = _campo("Email:")
        entry_id = _campo("Identificación (Opcional):")
        entry_nombre.focus_set()

        def guardar():
            nom = entry_nombre.get().strip()
            if not nom:
                messagebox.showwarning("Error", "El nombre es obligatorio", parent=win)
                return

            with database.sqlite3.connect(database.DB_NAME) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO clientes (nombre, telefono, email, identificacion)
                    VALUES (?, ?, ?, ?)
                """, (nom, entry_tel.get().strip(), entry_email.get().strip(), entry_id.get().strip()))
                conn.commit()

            messagebox.showinfo("Éxito", "Cliente guardado.", parent=win)
            self.cargar_datos()
            win.destroy()

        ctk.CTkButton(
            win, text="Guardar Cliente", command=guardar,
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT,
            height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"),
        ).pack(fill=tk.X, padx=20, pady=14)

    def eliminar_cliente(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona un cliente para eliminar.")
            return

        if messagebox.askyesno("Confirmar", "¿Estás seguro de eliminar este cliente? No podrás deshacerlo."):
            cliente_id = self.tabla.item(seleccion[0])["values"][0]
            with database.sqlite3.connect(database.DB_NAME) as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM clientes WHERE id = ?", (cliente_id,))
                conn.commit()
            self.cargar_datos()
