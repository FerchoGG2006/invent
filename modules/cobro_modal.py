"""
Modal unificado de cobro rápido para Colombia (mostrador, mesas, barra, domicilios y cobro parcial):
- Medios de pago: Efectivo, Nequi, Daviplata, Transferencia, Datáfono, Mixto, Fiado
- Calculadora instantánea de vueltas con botones de billetes colombianos ($5k..$100k)
- Propina voluntaria (+10% en un clic) y descuentos con control de PIN de Administrador
- Opciones rápidas de ticket: Solo Guardar, Imprimir Térmica, Enviar por WhatsApp
"""
import tkinter as tk
from tkinter import messagebox, simpledialog
import customtkinter as ctk
import database
from utils.fiscal import calcular_impuestos, generar_codigo_fiscal
from utils.tickets import generar_texto_ticket, abrir_whatsapp
from utils.branding import BRAND_DARK, BRAND_GOLD_LIGHT
from utils import theme as T
from utils.ui_components import mejorar_scroll_frame


def mostrar_modal_cobro(
    app,
    items,
    metodo_inicial="Efectivo",
    descuento_inicial=0.0,
    propina_inicial=0.0,
    valor_domicilio=0.0,
    cliente_nombre="",
    cliente_identificacion="",
    cliente_telefono="",
    mesa_nombre="",
    tipo_servicio="Mostrador",
    domiciliario="",
    direccion_domicilio="",
    es_cortesia=0,
    autorizado_por="",
):
    """
    Abre la ventana de cobro, registra atómicamente la venta y gestiona la emisión del ticket.
    Retorna (exito: bool, resultado: dict).
    """
    if not items:
        messagebox.showwarning("Carrito vacío", "No hay productos para cobrar.")
        return False, {}

    subtotal = sum(float(it["precio"]) * int(it["cantidad"]) for it in items)
    propina_pct_cfg = float((app.config or {}).get("propina_porcentaje", 10.0))

    estado = {"exito": False, "resultado": {}}

    # Si es cortesía ya autorizada, procesar directo sin pedir dinero
    if es_cortesia:
        ok, msg, res = database.procesar_venta_carrito(
            carrito=items,
            metodo_pago="Cortesía",
            descuento=0.0,
            propina=0.0,
            cliente_nombre=cliente_nombre,
            cliente_identificacion=cliente_identificacion,
            cliente_telefono=cliente_telefono,
            es_cortesia=1,
            autorizado_por=autorizado_por,
            mesa_nombre=mesa_nombre,
            tipo_servicio=tipo_servicio,
            domiciliario=domiciliario,
            valor_domicilio=0.0,
            usuario_id=app.current_user["id"] if getattr(app, "current_user", None) else 1,
        )
        if not ok:
            messagebox.showerror("Error", msg)
            return False, {}
        _mostrar_post_venta(
            app, items, "Cortesía", subtotal, 0.0, 0.0, 0.0, 0.0, [], 0.0, 0.0,
            cliente_nombre, cliente_identificacion, cliente_telefono, mesa_nombre,
            domiciliario, direccion_domicilio, res.get("ticket_grupo", ""), True, autorizado_por
        )
        return True, res

    win = ctk.CTkToplevel(app.root)
    win.title(f"Cobrar - {mesa_nombre}" if mesa_nombre else "Cobrar Venta")
    win.geometry("560x640")
    win.configure(fg_color=T.CANVAS_BG)
    win.transient(app.root)
    win.grab_set()

    win.update_idletasks()
    x = (win.winfo_screenwidth() // 2) - 280
    y = max(15, (win.winfo_screenheight() // 2) - 320)
    win.geometry(f"+{x}+{y}")

    # Header obsidiana elegante
    hdr = ctk.CTkFrame(win, fg_color=BRAND_DARK, corner_radius=0, height=54)
    hdr.pack(fill=tk.X)
    hdr.pack_propagate(False)
    titulo_hdr = f"COBRAR CUENTA  •  {mesa_nombre.upper()}" if mesa_nombre else "COBRAR VENTA"
    ctk.CTkLabel(hdr, text=titulo_hdr, font=("Segoe UI", 13, "bold"), text_color=BRAND_GOLD_LIGHT).pack(pady=15)

    body = ctk.CTkScrollableFrame(win, fg_color="transparent")
    mejorar_scroll_frame(body, ancho=8)
    body.pack(fill=tk.BOTH, expand=True, padx=18, pady=10)

    # Tarjeta resumen de totales
    card_tot = ctk.CTkFrame(body, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
    card_tot.pack(fill=tk.X, pady=(0, 10))

    fila_sub = ctk.CTkFrame(card_tot, fg_color="transparent")
    fila_sub.pack(fill=tk.X, padx=14, pady=(10, 4))
    ctk.CTkLabel(fila_sub, text=f"Subtotal ({sum(int(i['cantidad']) for i in items)} uds):", font=("Segoe UI", 11, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
    ctk.CTkLabel(fila_sub, text=f"${subtotal:,.0f}", font=("Segoe UI", 12, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.RIGHT)

    if valor_domicilio > 0:
        fila_dom = ctk.CTkFrame(card_tot, fg_color="transparent")
        fila_dom.pack(fill=tk.X, padx=14, pady=2)
        ctk.CTkLabel(fila_dom, text="Valor Domicilio:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
        ctk.CTkLabel(fila_dom, text=f"${valor_domicilio:,.0f}", font=("Segoe UI", 11, "bold"), text_color=T.TEXT_PRIMARY).pack(side=tk.RIGHT)

    # Controles Descuento y Propina
    fila_adj = ctk.CTkFrame(card_tot, fg_color="transparent")
    fila_adj.pack(fill=tk.X, padx=14, pady=6)

    ctk.CTkLabel(fila_adj, text="Descuento ($):", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
    ent_desc = ctk.CTkEntry(fila_adj, width=85, height=28, justify="right")
    ent_desc.pack(side=tk.LEFT, padx=(4, 14))
    ent_desc.insert(0, f"{float(descuento_inicial or 0):.0f}")

    ctk.CTkLabel(fila_adj, text="Propina ($):", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
    ent_prop = ctk.CTkEntry(fila_adj, width=85, height=28, justify="right")
    ent_prop.pack(side=tk.LEFT, padx=(4, 6))
    ent_prop.insert(0, f"{float(propina_inicial or 0):.0f}")

    def aplicar_propina_pct():
        val = round(subtotal * (propina_pct_cfg / 100.0))
        ent_prop.delete(0, tk.END)
        ent_prop.insert(0, f"{val:.0f}")
        recalcular_todo()

    def quitar_propina():
        ent_prop.delete(0, tk.END)
        ent_prop.insert(0, "0")
        recalcular_todo()

    ctk.CTkButton(fila_adj, text=f"+{propina_pct_cfg:.0f}%", width=48, height=26, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 9, "bold"), command=aplicar_propina_pct).pack(side=tk.LEFT, padx=2)
    ctk.CTkButton(fila_adj, text="0%", width=36, height=26, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.TEXT_MUTED, font=("Segoe UI", 9, "bold"), command=quitar_propina).pack(side=tk.LEFT, padx=2)

    lbl_total_big = ctk.CTkLabel(card_tot, text=f"TOTAL A PAGAR: ${subtotal + valor_domicilio:,.0f}", font=("Segoe UI", 22, "bold"), text_color=T.TEXT_PRIMARY)
    lbl_total_big.pack(pady=(6, 12))

    # Selector de Medio de Pago (Botones sobrios: activo en Obsidiana, inactivos en neutro)
    ctk.CTkLabel(body, text="MEDIO DE PAGO", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_MUTED).pack(anchor=tk.W, pady=(2, 4))
    metodo_var = tk.StringVar(value=metodo_inicial if metodo_inicial in database.METODOS_PAGO else "Efectivo")

    frame_metodos = ctk.CTkFrame(body, fg_color="transparent")
    frame_metodos.pack(fill=tk.X, pady=(0, 8))

    botones_metodo = {}
    estilo_metodos = [
        ("Efectivo", "Efectivo"),
        ("Nequi", "Nequi"),
        ("Daviplata", "Daviplata"),
        ("Transferencia", "Transf."),
        ("Datáfono", "Datáfono"),
        ("Mixto", "Mixto"),
        ("Fiado", "Fiado"),
    ]

    row1 = ctk.CTkFrame(frame_metodos, fg_color="transparent"); row1.pack(fill=tk.X, pady=2)
    row2 = ctk.CTkFrame(frame_metodos, fg_color="transparent"); row2.pack(fill=tk.X, pady=2)

    for idx, (clave, texto) in enumerate(estilo_metodos):
        cont = row1 if idx < 4 else row2
        btn = ctk.CTkButton(
            cont, text=texto, height=34, corner_radius=8, font=("Segoe UI", 10, "bold"),
            border_width=1, command=lambda m=clave: seleccionar_metodo(m)
        )
        btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
        botones_metodo[clave] = btn

    # Contenedor dinámico según el medio de pago
    frame_dinamico = ctk.CTkFrame(body, fg_color=T.SURFACE_BG, border_color=T.BORDER_SUBTLE, border_width=1, corner_radius=12)
    frame_dinamico.pack(fill=tk.X, pady=6)

    # -- Subpanel EFECTIVO (Calculadora de vueltas)
    panel_efectivo = ctk.CTkFrame(frame_dinamico, fg_color="transparent")
    ctk.CTkLabel(panel_efectivo, text="¿Con cuánto paga el cliente? (Efectivo)", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, padx=14, pady=(10, 4))

    ent_recibido = ctk.CTkEntry(panel_efectivo, font=("Segoe UI", 16, "bold"), height=40, justify="center", placeholder_text="Monto recibido...")
    ent_recibido.pack(fill=tk.X, padx=14, pady=(0, 8))

    frame_billetes = ctk.CTkFrame(panel_efectivo, fg_color="transparent")
    frame_billetes.pack(fill=tk.X, padx=12, pady=(0, 8))

    lbl_cambio = ctk.CTkLabel(panel_efectivo, text="VUELTAS / CAMBIO: $0", font=("Segoe UI", 18, "bold"), text_color=T.SUCCESS_TEXT)
    lbl_cambio.pack(pady=(4, 12))

    # -- Subpanel MIXTO
    panel_mixto = ctk.CTkFrame(frame_dinamico, fg_color="transparent")
    ctk.CTkLabel(panel_mixto, text="Distribuye el pago entre medios:", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, padx=14, pady=(10, 6))
    mixto_entries = {}

    def get_total_actual():
        try:
            d = max(0.0, float((ent_desc.get() or "0").replace(",", "")))
        except ValueError:
            d = 0.0
        try:
            p = max(0.0, float((ent_prop.get() or "0").replace(",", "")))
        except ValueError:
            p = 0.0
        return max(0.0, subtotal - d) + p + valor_domicilio, d, p

    def completar_resto_mixto(clave_target):
        tot, _, _ = get_total_actual()
        suma_otros = 0.0
        for k, e in mixto_entries.items():
            if k == clave_target:
                continue
            try:
                suma_otros += float((e.get() or "0").replace(",", ""))
            except ValueError:
                pass
        resto = max(0.0, tot - suma_otros)
        mixto_entries[clave_target].delete(0, tk.END)
        mixto_entries[clave_target].insert(0, f"{resto:.0f}")
        actualizar_resumen_mixto()

    lbl_mixto_estado = ctk.CTkLabel(panel_mixto, text="Falta por cubrir: $0", font=("Segoe UI", 11, "bold"), text_color=T.WARNING_TEXT)

    def actualizar_resumen_mixto(_e=None):
        tot, _, _ = get_total_actual()
        suma = 0.0
        for e in mixto_entries.values():
            try:
                suma += float((e.get() or "0").replace(",", ""))
            except ValueError:
                pass
        dif = tot - suma
        if abs(dif) < 1:
            lbl_mixto_estado.configure(text="Pago mixto cuadrado exactamente", text_color=T.SUCCESS_TEXT)
        elif dif > 0:
            lbl_mixto_estado.configure(text=f"Falta por asignar: ${dif:,.0f}", text_color=T.WARNING_TEXT)
        else:
            lbl_mixto_estado.configure(text=f"Excede el total en: ${abs(dif):,.0f}", text_color=T.DANGER_TEXT)

    for mp in database.METODOS_PAGO_INDIVIDUALES:
        f_mp = ctk.CTkFrame(panel_mixto, fg_color="transparent")
        f_mp.pack(fill=tk.X, padx=14, pady=3)
        ctk.CTkLabel(f_mp, text=f"{mp}:", width=110, anchor="w", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(side=tk.LEFT)
        e_mp = ctk.CTkEntry(f_mp, width=120, height=28, justify="right")
        e_mp.insert(0, "0")
        e_mp.pack(side=tk.LEFT, padx=6, fill=tk.X, expand=True)
        e_mp.bind("<KeyRelease>", actualizar_resumen_mixto)
        ctk.CTkButton(f_mp, text="Resto", width=62, height=26, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 9, "bold"), command=lambda k=mp: completar_resto_mixto(k)).pack(side=tk.RIGHT)
        mixto_entries[mp] = e_mp

    lbl_mixto_estado.pack(pady=(6, 10))

    # -- Subpanel FIADO
    panel_fiado = ctk.CTkFrame(frame_dinamico, fg_color="transparent")
    ctk.CTkLabel(panel_fiado, text="Datos del cliente para cuenta por cobrar (Fiado):", font=("Segoe UI", 10, "bold"), text_color=T.TEXT_SECONDARY).pack(anchor=tk.W, padx=14, pady=(10, 4))
    ent_fiado_nom = ctk.CTkEntry(panel_fiado, placeholder_text="Nombre completo del cliente *", height=32)
    ent_fiado_nom.pack(fill=tk.X, padx=14, pady=3)
    if cliente_nombre:
        ent_fiado_nom.insert(0, cliente_nombre)
    ent_fiado_tel = ctk.CTkEntry(panel_fiado, placeholder_text="WhatsApp / Teléfono (Opcional, para cobrar)", height=32)
    ent_fiado_tel.pack(fill=tk.X, padx=14, pady=(3, 12))
    if cliente_telefono:
        ent_fiado_tel.insert(0, cliente_telefono)

    # -- Subpanel DIGITAL (Nequi / Daviplata / Transferencia / Datáfono)
    panel_digital = ctk.CTkFrame(frame_dinamico, fg_color="transparent")
    lbl_digital_msg = ctk.CTkLabel(panel_digital, text="", font=("Segoe UI", 11, "bold"), text_color=T.TEXT_SECONDARY, justify=tk.CENTER)
    lbl_digital_msg.pack(pady=18, padx=14)

    def set_billete(valor):
        if valor == "EXACTO":
            tot, _, _ = get_total_actual()
            ent_recibido.delete(0, tk.END)
            ent_recibido.insert(0, f"{tot:.0f}")
        else:
            ent_recibido.delete(0, tk.END)
            ent_recibido.insert(0, str(valor))
        recalcular_todo()

    for lbl_b, val_b in [("Exacto", "EXACTO"), ("$10k", 10000), ("$20k", 20000), ("$50k", 50000), ("$100k", 100000)]:
        ctk.CTkButton(
            frame_billetes, text=lbl_b, height=30, font=("Segoe UI", 10, "bold"),
            fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1,
            text_color=T.NEUTRAL_TEXT, command=lambda v=val_b: set_billete(v)
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

    def recalcular_todo(_e=None):
        tot, _d, _p = get_total_actual()
        lbl_total_big.configure(text=f"TOTAL A PAGAR: ${tot:,.0f}")
        if metodo_var.get() == "Efectivo":
            try:
                rec = float((ent_recibido.get() or "0").replace(",", "").replace("$", ""))
            except ValueError:
                rec = 0.0
            if rec <= 0:
                lbl_cambio.configure(text="VUELTAS / CAMBIO: $0 (Pago exacto)", text_color=T.TEXT_MUTED)
            elif rec >= tot:
                lbl_cambio.configure(text=f"VUELTAS / CAMBIO: ${rec - tot:,.0f}", text_color=T.SUCCESS_TEXT)
            else:
                lbl_cambio.configure(text=f"FALTAN: ${tot - rec:,.0f}", text_color=T.DANGER_TEXT)
        elif metodo_var.get() == "Mixto":
            actualizar_resumen_mixto()

    def seleccionar_metodo(m):
        metodo_var.set(m)
        for k, btn in botones_metodo.items():
            if k == m:
                btn.configure(fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, border_color=T.ACTIVE_BG)
            else:
                btn.configure(fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, text_color=T.NEUTRAL_TEXT, border_color=T.NEUTRAL_BORDER)

        for p in (panel_efectivo, panel_mixto, panel_fiado, panel_digital):
            p.pack_forget()

        if m == "Efectivo":
            panel_efectivo.pack(fill=tk.X)
            ent_recibido.focus_set()
        elif m == "Mixto":
            panel_mixto.pack(fill=tk.X)
            actualizar_resumen_mixto()
        elif m == "Fiado":
            panel_fiado.pack(fill=tk.X)
            ent_fiado_nom.focus_set()
        else:
            lbl_digital_msg.configure(text=f"Pago con {m}\nVerifica la aprobación o comprobante antes de confirmar.")
            panel_digital.pack(fill=tk.X)
        recalcular_todo()

    ent_desc.bind("<KeyRelease>", recalcular_todo)
    ent_prop.bind("<KeyRelease>", recalcular_todo)
    ent_recibido.bind("<KeyRelease>", recalcular_todo)
    seleccionar_metodo(metodo_var.get())

    procesando = {"activo": False}

    # Botón Confirmar Cobro (protegido contra doble envío)
    def confirmar_cobro(event=None):
        if procesando["activo"]:
            return
        tot, descuento, propina = get_total_actual()
        mp = metodo_var.get()

        # Control antifraude: si el cajero aplica descuento > 0, pedir PIN de Admin
        if descuento > 0 and hasattr(app, "es_admin") and not app.es_admin():
            ok_adm, _ = app.solicitar_autorizacion_admin(f"Aplicar descuento de {T.fmt_cop(descuento)} requiere autorización de Administrador.")
            if not ok_adm:
                return

        pagos_mixtos = []
        monto_recibido = 0.0
        cambio = 0.0
        cli_nom = cliente_nombre
        cli_tel = cliente_telefono

        if mp == "Efectivo":
            rec_str = (ent_recibido.get() or "").strip().replace(",", "").replace("$", "")
            if rec_str:
                try:
                    monto_recibido = float(rec_str)
                except ValueError:
                    messagebox.showerror("Error", "Monto recibido inválido.", parent=win)
                    return
                if monto_recibido < tot - 0.01:
                    messagebox.showerror("Efectivo Insuficiente", f"El monto recibido ({T.fmt_cop(monto_recibido)}) es menor al total ({T.fmt_cop(tot)}).", parent=win)
                    return
                cambio = max(0.0, monto_recibido - tot)
            else:
                monto_recibido = tot
                cambio = 0.0

        elif mp == "Mixto":
            suma = 0.0
            for k, e in mixto_entries.items():
                try:
                    v = float((e.get() or "0").replace(",", "").replace("$", ""))
                except ValueError:
                    v = 0.0
                if v > 0:
                    pagos_mixtos.append((k, v))
                    suma += v
            if abs(suma - tot) > 1.0:
                messagebox.showerror("Pago Mixto", f"La suma ({T.fmt_cop(suma)}) debe coincidir con el total ({T.fmt_cop(tot)}).", parent=win)
                return

        elif mp == "Fiado":
            cli_nom = ent_fiado_nom.get().strip()
            cli_tel = ent_fiado_tel.get().strip()
            if not cli_nom:
                messagebox.showerror("Falta Cliente", "Para registrar un Fiado debes escribir el nombre del cliente.", parent=win)
                ent_fiado_nom.focus_set()
                return

        procesando["activo"] = True
        btn_confirmar.configure(state=tk.DISABLED, text="Procesando cobro…")
        win.update_idletasks()

        try:
            pais = (app.config or {}).get("pais_operacion", "Colombia")
            _neto, iva_calc, _tasa = calcular_impuestos(tot, pais)
            cod_fiscal, qr_url = generar_codigo_fiscal(pais, tot)
            uid = app.current_user["id"] if getattr(app, "current_user", None) else 1

            ok, msg, res = database.procesar_venta_carrito(
                carrito=items,
                metodo_pago=mp,
                descuento=descuento,
                propina=propina,
                pagos_mixtos=pagos_mixtos,
                cliente_nombre=cli_nom,
                cliente_identificacion=cliente_identificacion,
                cliente_telefono=cli_tel,
                impuestos_total=iva_calc,
                codigo_fiscal=cod_fiscal,
                fiscal_qr_url=qr_url,
                es_cortesia=0,
                autorizado_por="",
                mesa_nombre=mesa_nombre,
                tipo_servicio=tipo_servicio,
                domiciliario=domiciliario,
                valor_domicilio=valor_domicilio,
                monto_recibido=monto_recibido,
                cambio=cambio,
                usuario_id=uid,
            )
            if not ok:
                messagebox.showerror("Error al Cobrar", msg, parent=win)
                return

            estado["exito"] = True
            estado["resultado"] = res
            win.destroy()

            _mostrar_post_venta(
                app, items, mp, subtotal, descuento, propina, valor_domicilio, iva_calc,
                pagos_mixtos, monto_recibido, cambio, cli_nom, cliente_identificacion,
                cli_tel, mesa_nombre, domiciliario, direccion_domicilio,
                res.get("ticket_grupo", ""), False, ""
            )
        finally:
            procesando["activo"] = False
            try:
                if win.winfo_exists():
                    btn_confirmar.configure(state=tk.NORMAL, text="Confirmar Cobro (Enter)")
            except Exception:
                pass

    ent_recibido.bind("<Return>", confirmar_cobro)
    win.bind("<Escape>", lambda _e: win.destroy())

    frame_foot = ctk.CTkFrame(win, fg_color="transparent")
    frame_foot.pack(fill=tk.X, padx=18, pady=(0, 14))
    ctk.CTkButton(frame_foot, text="Cancelar", width=114, height=48, corner_radius=T.RADIUS_CONTROL, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.BORDER_SUBTLE, border_width=1, text_color=T.TEXT_PRIMARY, font=T.font(11, "bold"), command=win.destroy).pack(side=tk.LEFT)
    btn_confirmar = ctk.CTkButton(frame_foot, text="Confirmar Cobro (Enter)", height=48, corner_radius=12, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=T.font(13, "bold"), command=confirmar_cobro)
    btn_confirmar.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(10, 0))

    app.root.wait_window(win)
    return estado["exito"], estado["resultado"]


def _mostrar_post_venta(
    app, items, metodo_pago, subtotal, descuento, propina, valor_domicilio,
    iva_calc, pagos_mixtos, monto_recibido, cambio, cliente_nombre,
    cliente_identificacion, cliente_telefono, mesa_nombre, domiciliario,
    direccion_domicilio, ticket_id, es_cortesia, autorizado_por
):
    cajero = (app.current_user.get("nombre") or app.current_user.get("usuario")) if getattr(app, "current_user", None) else ""
    texto_ticket = generar_texto_ticket(
        config=app.config,
        items=items,
        metodo_pago=metodo_pago,
        subtotal=subtotal,
        descuento=descuento,
        propina=propina,
        valor_domicilio=valor_domicilio,
        iva_calculado=iva_calc,
        pagos_mixtos=pagos_mixtos,
        monto_recibido=monto_recibido,
        cambio=cambio,
        cliente_nombre=cliente_nombre,
        cliente_identificacion=cliente_identificacion,
        mesa_nombre=mesa_nombre,
        domiciliario=domiciliario,
        direccion_domicilio=direccion_domicilio,
        cajero=cajero,
        ticket_id=ticket_id,
        es_cortesia=es_cortesia,
        autorizado_por=autorizado_por,
    )

    win = ctk.CTkToplevel(app.root)
    win.title("Venta Registrada")
    win.geometry("410x310")
    win.configure(fg_color=T.CANVAS_BG)
    win.transient(app.root)
    win.grab_set()
    win.update_idletasks()
    win.geometry(f"+{(win.winfo_screenwidth() // 2) - 205}+{(win.winfo_screenheight() // 2) - 155}")

    hdr = ctk.CTkFrame(win, fg_color=BRAND_DARK, corner_radius=0, height=54)
    hdr.pack(fill=tk.X)
    hdr.pack_propagate(False)
    ctk.CTkLabel(hdr, text="COBRO REGISTRADO CON ÉXITO", font=("Segoe UI", 12, "bold"), text_color=BRAND_GOLD_LIGHT).pack(pady=15)

    if cambio > 0:
        ctk.CTkLabel(win, text=f"ENTREGAR VUELTAS: ${cambio:,.0f}", font=("Segoe UI", 18, "bold"), text_color=T.SUCCESS_TEXT).pack(pady=(14, 4))
    else:
        total_f = max(0.0, subtotal - descuento) + propina + valor_domicilio
        ctk.CTkLabel(win, text=f"Total cobrado ({metodo_pago}): ${total_f:,.0f}", font=("Segoe UI", 14, "bold"), text_color=T.TEXT_PRIMARY).pack(pady=(14, 4))

    ctk.CTkLabel(win, text=f"Ticket #{ticket_id}  •  ¿Deseas entregar comprobante?", font=("Segoe UI", 10), text_color=T.TEXT_MUTED).pack(pady=(0, 12))

    def imprimir():
        imp = (app.config or {}).get("impresora_ticket", "")
        if not imp:
            messagebox.showwarning("Impresora", "No hay impresora térmica configurada en Ajustes.", parent=win)
            return
        from utils.printer import enviar_impresion_directa
        ok, m = enviar_impresion_directa(imp, texto_ticket)
        if not ok:
            messagebox.showerror("Error de Impresión", m, parent=win)
        win.destroy()

    def whatsapp():
        tel = cliente_telefono
        if not tel:
            tel = simpledialog.askstring("Enviar por WhatsApp", "Número de WhatsApp del cliente (ej: 3001234567):", parent=win)
        if tel:
            abrir_whatsapp(tel, texto_ticket)
        win.destroy()

    btns = ctk.CTkFrame(win, fg_color="transparent")
    btns.pack(fill=tk.X, padx=20, pady=6)
    ctk.CTkButton(btns, text="Imprimir Ticket", height=40, corner_radius=8, fg_color=T.ACTIVE_BG, hover_color=T.ACTIVE_HOVER, text_color=T.ACTIVE_TEXT, font=("Segoe UI", 11, "bold"), command=imprimir).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
    ctk.CTkButton(btns, text="Enviar WhatsApp", height=40, corner_radius=8, fg_color=T.NEUTRAL_BG, hover_color=T.NEUTRAL_HOVER, border_color=T.NEUTRAL_BORDER, border_width=1, text_color=T.NEUTRAL_TEXT, font=("Segoe UI", 11, "bold"), command=whatsapp).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(5, 0))

    btn_listo = ctk.CTkButton(win, text="Listo / No Imprimir (Enter)", height=36, corner_radius=8, fg_color=T.PRIMARY_BG, hover_color=T.PRIMARY_HOVER, text_color=T.PRIMARY_TEXT, font=("Segoe UI", 10, "bold"), command=win.destroy)
    btn_listo.pack(fill=tk.X, padx=20, pady=(8, 12))
    win.bind("<Return>", lambda e: win.destroy())
    win.bind("<Escape>", lambda e: win.destroy())
    btn_listo.focus_set()

    app.root.wait_window(win)
