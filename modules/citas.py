import tkinter as tk
from tkinter import ttk, messagebox
import customtkinter as ctk
import database
from datetime import datetime
from utils import theme as T
from utils.ui_components import crear_dialogo


class CitasTab:
    def __init__(self, app):
        self.app = app
        self.tab = app.tab_citas
        self.construir_tab()
        self.cargar_datos()

    def construir_tab(self):
        frame_controles = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_controles.pack(fill=tk.X, padx=15, pady=10)

        ctk.CTkLabel(frame_controles, text="AGENDA DE CITAS", font=T.font(16, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        btn_nueva = ctk.CTkButton(
            frame_controles, text="+ Nueva Cita",
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT,
            height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"),
            command=self.modal_nueva_cita,
        )
        btn_nueva.pack(side=tk.RIGHT, padx=5)

        self.btn_hoy = ctk.CTkButton(
            frame_controles, text="Hoy",
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1,
            text_color=T.NEUTRAL_TEXT, height=38, corner_radius=T.RADIUS_CONTROL, width=80, font=T.font(11, "bold"),
            command=self.cargar_datos,
        )
        self.btn_hoy.pack(side=tk.RIGHT, padx=10)

        frame_tabla = ctk.CTkFrame(self.tab, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=T.RADIUS_PANEL)
        frame_tabla.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        columnas = ("id", "hora", "cliente", "telefono", "servicio", "barbero", "estado")
        self.tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings")

        headers = [("ID", 40), ("Hora", 120), ("Cliente", 180), ("Teléfono", 100), ("Servicio", 150), ("Barbero", 120), ("Estado", 100)]
        for col, (texto, ancho) in zip(columnas, headers):
            self.tabla.heading(col, text=texto)
            self.tabla.column(col, width=ancho, anchor=tk.CENTER if col != "cliente" else tk.W)

        scrollbar = ttk.Scrollbar(frame_tabla, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscroll=scrollbar.set)

        self.tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0), pady=10)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 10), pady=10)

        frame_acciones = ctk.CTkFrame(self.tab, fg_color="transparent")
        frame_acciones.pack(fill=tk.X, padx=15, pady=10)

        btn_completar = ctk.CTkButton(
            frame_acciones, text="Marcar Completada",
            fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT,
            height=38, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"),
            command=self.marcar_completada,
        )
        btn_completar.pack(side=tk.LEFT, padx=5)

        btn_cancelar = ctk.CTkButton(
            frame_acciones, text="Cancelar Cita",
            fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER,
            border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT,
            height=38, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"),
            command=self.cancelar_cita,
        )
        btn_cancelar.pack(side=tk.LEFT, padx=5)

    def cargar_datos(self):
        for item in self.tabla.get_children():
            self.tabla.delete(item)

        with database.sqlite3.connect(database.DB_NAME) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("""
                    SELECT id, fecha_cita, cliente_nombre, cliente_telefono, servicio, barbero, estado
                    FROM citas
                    ORDER BY fecha_cita ASC
                """)
                citas = cursor.fetchall()
                for c in citas:
                    self.tabla.insert("", tk.END, values=(c[0], c[1], c[2], c[3] or "", c[4] or "Corte", c[5] or "Cualquiera", c[6]))
            except Exception as e:
                print(f"Error cargando citas: {e}")

    def modal_nueva_cita(self):
        win = crear_dialogo(self.app.root, "Agendar Cita", width=420, height=470)

        ctk.CTkLabel(win, text="Nueva Cita", font=T.font(13, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=(15, 10))

        frame_form = ctk.CTkFrame(win, fg_color="transparent")
        frame_form.pack(fill=tk.BOTH, expand=True, padx=20)

        def _campo(lbl, default=""):
            ctk.CTkLabel(frame_form, text=lbl, font=T.font(10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, pady=(5, 2))
            e = ctk.CTkEntry(frame_form, height=34, corner_radius=T.RADIUS_CONTROL, fg_color=T.SURFACE_BG, border_color=T.BORDER_STRONG, text_color=T.TEXT_PRIMARY, font=T.font(11))
            e.pack(fill=tk.X, pady=(0, 4))
            if default:
                e.insert(0, default)
            return e

        entry_nombre = _campo("Nombre del Cliente:")
        entry_tel = _campo("Teléfono:")
        entry_fecha = _campo("Fecha y Hora (Ej: 2026-06-25 14:30):", datetime.now().strftime("%Y-%m-%d 12:00"))
        entry_servicio = _campo("Servicio:", "Corte clásico")
        entry_barbero = _campo("Barbero (Opcional):")
        entry_nombre.focus_set()

        def guardar():
            nom = entry_nombre.get().strip()
            fec = entry_fecha.get().strip()
            if not nom or not fec:
                messagebox.showwarning("Error", "El nombre y la fecha son obligatorios", parent=win)
                return

            with database.sqlite3.connect(database.DB_NAME) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO citas (cliente_nombre, cliente_telefono, fecha_cita, servicio, barbero, estado)
                    VALUES (?, ?, ?, ?, ?, 'Pendiente')
                """, (nom, entry_tel.get().strip(), fec, entry_servicio.get().strip(), entry_barbero.get().strip()))
                conn.commit()

            messagebox.showinfo("Éxito", "Cita agendada.", parent=win)
            self.cargar_datos()
            win.destroy()

        ctk.CTkButton(
            win, text="Agendar Cita", command=guardar,
            fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT,
            height=T.HEIGHT_BUTTON, corner_radius=T.RADIUS_CONTROL, font=T.font(11, "bold"),
        ).pack(fill=tk.X, padx=20, pady=14)

    def cambiar_estado(self, nuevo_estado):
        seleccion = self.tabla.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Selecciona una cita primero.")
            return

        cita_id = self.tabla.item(seleccion[0])["values"][0]
        with database.sqlite3.connect(database.DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE citas SET estado = ? WHERE id = ?", (nuevo_estado, cita_id))
            conn.commit()
        self.cargar_datos()

    def marcar_completada(self):
        self.cambiar_estado("Completada")

    def cancelar_cita(self):
        if messagebox.askyesno("Confirmar", "¿Seguro que deseas cancelar esta cita?"):
            self.cambiar_estado("Cancelada")
