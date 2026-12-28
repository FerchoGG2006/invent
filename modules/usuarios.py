"""
Módulo de Gestión de Usuarios y Roles (Administrador, Cajero, Mesero).
Solo accesible por Administradores.
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import customtkinter as ctk
import database
from utils.branding import BRAND_DARK, BRAND_GOLD_LIGHT
from utils import theme as T


def mostrar_gestion_usuarios(app):
    """Muestra la ventana de gestión de usuarios (CRUD + cambio de rol y contraseña)."""
    if hasattr(app, "solicitar_autorizacion_admin"):
        ok_admin, _ = app.solicitar_autorizacion_admin("Gestionar usuarios y roles requiere permisos de Administrador.")
        if not ok_admin:
            return

    win = ctk.CTkToplevel(app.root)
    win.title("Gestión de Usuarios y Roles")
    win.geometry("560x520")
    win.configure(fg_color=T.CANVAS_BG)
    win.resizable(False, False)
    win.grab_set()

    win.update_idletasks()
    x = (win.winfo_screenwidth() // 2) - 280
    y = (win.winfo_screenheight() // 2) - 260
    win.geometry(f"+{x}+{y}")

    frame_header = ctk.CTkFrame(win, fg_color=BRAND_DARK, corner_radius=0, height=58)
    frame_header.pack(fill=tk.X)
    frame_header.pack_propagate(False)
    ctk.CTkLabel(frame_header, text="GESTIÓN DE USUARIOS Y PERMISOS", font=("Segoe UI", 12, "bold"), text_color=BRAND_GOLD_LIGHT).pack(pady=16)

    ctk.CTkLabel(
        win,
        text="• Administrador: Acceso total (costos, utilidades, anulaciones, cierre completo).\n"
             "• Cajero / Mesero: Solo ventas, mesas, caja ciega y fiados (sin ver costos ni borrar).",
        font=("Segoe UI", 9), text_color=T.TEXT_MUTED, justify=tk.LEFT
    ).pack(anchor=tk.W, padx=22, pady=(10, 4))

    frame_content = ctk.CTkFrame(win, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
    frame_content.pack(fill=tk.BOTH, expand=True, padx=20, pady=(4, 18))

    frame_tabla = ctk.CTkFrame(frame_content, fg_color="transparent")
    frame_tabla.pack(fill=tk.BOTH, expand=True, padx=15, pady=12)

    columnas = ("id", "nombre", "usuario", "rol")
    tabla = ttk.Treeview(frame_tabla, columns=columnas, show="headings", height=10)
    headers = [("ID", 40), ("Nombre", 170), ("Usuario", 110), ("Rol", 120)]
    for col, (texto, ancho) in zip(columnas, headers):
        tabla.heading(col, text=texto)
        tabla.column(col, width=ancho, anchor=tk.CENTER if col in ("id", "rol") else tk.W)
    tabla.pack(fill=tk.BOTH, expand=True)

    def actualizar_tabla():
        for item in tabla.get_children():
            tabla.delete(item)
        for u in database.obtener_usuarios():
            # (id, usuario, rol, nombre)
            tabla.insert("", tk.END, values=(u[0], u[3], u[1], u[2]))

    actualizar_tabla()

    frame_botones = ctk.CTkFrame(frame_content, fg_color="transparent")
    frame_botones.pack(fill=tk.X, padx=15, pady=12)

    def nuevo_usuario():
        win_nuevo = ctk.CTkToplevel(win)
        win_nuevo.title("Nuevo Usuario")
        win_nuevo.geometry("360x420")
        win_nuevo.configure(fg_color=T.CANVAS_BG)
        win_nuevo.grab_set()

        ctk.CTkLabel(win_nuevo, text="NUEVO USUARIO", font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=15)

        frame_form = ctk.CTkFrame(win_nuevo, fg_color="transparent")
        frame_form.pack(fill=tk.BOTH, expand=True, padx=22)

        ctk.CTkLabel(frame_form, text="Nombre Completo:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor="w")
        ent_nombre = ctk.CTkEntry(frame_form)
        ent_nombre.pack(fill=tk.X, pady=(0, 10))

        ctk.CTkLabel(frame_form, text="Usuario (Login):", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor="w")
        ent_usuario = ctk.CTkEntry(frame_form)
        ent_usuario.pack(fill=tk.X, pady=(0, 10))

        ctk.CTkLabel(frame_form, text="Contraseña / PIN:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor="w")
        ent_pass = ctk.CTkEntry(frame_form, show="*")
        ent_pass.pack(fill=tk.X, pady=(0, 10))

        ctk.CTkLabel(frame_form, text="Rol:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor="w")
        combo_rol = ctk.CTkComboBox(frame_form, values=["Cajero", "Mesero", "Administrador"])
        combo_rol.pack(fill=tk.X, pady=(0, 18))
        combo_rol.set("Cajero")

        def guardar_usr():
            n = ent_nombre.get().strip()
            u = ent_usuario.get().strip()
            p = ent_pass.get().strip()
            r = combo_rol.get()
            if not n or not u or len(p) < 4:
                messagebox.showerror("Error", "Completa todos los campos (contraseña mínimo 4 caracteres).", parent=win_nuevo)
                return
            if database.crear_usuario(u, p, r, nombre=n):
                messagebox.showinfo("Éxito", "Usuario creado correctamente.", parent=win_nuevo)
                actualizar_tabla()
                win_nuevo.destroy()
            else:
                messagebox.showerror("Error", "El nombre de usuario ya existe.", parent=win_nuevo)

        ctk.CTkButton(win_nuevo, text="Guardar", fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=("Segoe UI", 10, "bold"), height=36, corner_radius=8, command=guardar_usr).pack(pady=14, padx=22, fill=tk.X)

    def cambiar_clave():
        sel = tabla.selection()
        if not sel:
            messagebox.showwarning("Atención", "Selecciona un usuario.", parent=win)
            return
        item = tabla.item(sel[0])["values"]
        nueva = simpledialog.askstring("Cambiar Contraseña", f"Nueva contraseña para '{item[2]}':", show="*", parent=win)
        if nueva and len(nueva.strip()) >= 4:
            database.cambiar_clave_usuario(int(item[0]), nueva.strip())
            messagebox.showinfo("Éxito", "Contraseña actualizada.", parent=win)
        elif nueva is not None:
            messagebox.showwarning("Atención", "La contraseña debe tener al menos 4 caracteres.", parent=win)

    def eliminar_usuario():
        sel = tabla.selection()
        if not sel:
            messagebox.showwarning("Atención", "Selecciona un usuario.", parent=win)
            return
        item = tabla.item(sel[0])["values"]
        uid = int(item[0])
        urol = item[3]
        actual_id = app.current_user["id"] if getattr(app, "current_user", None) else None
        if uid == actual_id:
            messagebox.showerror("Error", "No puedes eliminar tu propio usuario mientras estás en sesión.", parent=win)
            return
        if urol == "Administrador":
            admins = [u for u in database.obtener_usuarios() if u[2] == "Administrador"]
            if len(admins) <= 1:
                messagebox.showerror("Error", "Debe existir al menos un Administrador.", parent=win)
                return
        if messagebox.askyesno("Eliminar", f"¿Eliminar al usuario '{item[2]}'?", parent=win):
            ok, msg = database.eliminar_usuario(uid)
            if ok:
                actualizar_tabla()
            else:
                messagebox.showerror("Error", msg, parent=win)

    ctk.CTkButton(frame_botones, text="+ Nuevo", font=("Segoe UI", 10, "bold"), fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, height=34, corner_radius=8, width=100, command=nuevo_usuario).pack(side=tk.LEFT, padx=4)
    ctk.CTkButton(frame_botones, text="Cambiar Clave", font=("Segoe UI", 10, "bold"), fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, height=34, corner_radius=8, width=115, command=cambiar_clave).pack(side=tk.LEFT, padx=4)
    ctk.CTkButton(frame_botones, text="Eliminar", font=("Segoe UI", 10, "bold"), fg_color=T.DANGER_SOFT_BG, hover_color=T.DANGER_SOFT_HOVER, border_color=T.DANGER_SOFT_BORDER, border_width=1, text_color=T.DANGER_TEXT, height=34, corner_radius=8, width=95, command=eliminar_usuario).pack(side=tk.RIGHT, padx=4)
