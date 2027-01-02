"""
Generador centralizado de tickets térmicos (58mm/80mm), comandas de barra/cocina,
pre-cuentas de mesa, cierres de turno y envío rápido por WhatsApp.
"""
import datetime
import textwrap
import urllib.parse
import webbrowser


ANCHO = 32  # Compatible con rollos térmicos estándar de 58mm


def _centrar(texto, ancho=ANCHO):
    texto = (texto or "").strip()
    if len(texto) >= ancho:
        return texto[:ancho]
    return texto.center(ancho)


def _linea_par(izq, der, ancho=ANCHO):
    izq = str(izq)
    der = str(der)
    espacios = max(1, ancho - len(izq) - len(der))
    if len(izq) + len(der) + 1 > ancho:
        izq = izq[: max(1, ancho - len(der) - 1)]
        espacios = 1
    return f"{izq}{' ' * espacios}{der}"


def generar_texto_ticket(
    config,
    items,
    metodo_pago,
    subtotal=None,
    descuento=0.0,
    propina=0.0,
    valor_domicilio=0.0,
    iva_calculado=0.0,
    pagos_mixtos=None,
    monto_recibido=0.0,
    cambio=0.0,
    cliente_nombre="",
    cliente_identificacion="",
    mesa_nombre="",
    domiciliario="",
    direccion_domicilio="",
    cajero="",
    ticket_id="",
    es_copia=False,
    es_cortesia=False,
    autorizado_por="",
    fecha_str=None,
):
    cfg = config or {}
    nombre_empresa = (cfg.get("nombre_empresa") or "MI NEGOCIO").upper()
    direccion = (cfg.get("direccion") or "").strip()
    telefono = (cfg.get("telefono") or "").strip()
    mensaje_pie = (cfg.get("mensaje_ticket") or "¡Gracias por su compra!").strip()
    fecha_txt = fecha_str or datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    if subtotal is None:
        subtotal = sum(float(it["precio"]) * int(it["cantidad"]) for it in items)
    total_final = max(0.0, float(subtotal) - float(descuento or 0)) + float(propina or 0) + float(valor_domicilio or 0)

    lineas = [
        "=" * ANCHO,
        _centrar(nombre_empresa),
    ]
    if direccion:
        lineas.append(_centrar(direccion))
    if telefono:
        lineas.append(_centrar(f"Tel: {telefono}"))
    lineas.append("=" * ANCHO)
    lineas.append(_centrar("COPIA DE COMPROBANTE" if es_copia else "COMPROBANTE DE CONSUMO"))
    if ticket_id:
        lineas.append(f"Ticket: #{ticket_id}")
    lineas.append(f"Fecha:  {fecha_txt}")
    if cajero:
        lineas.append(f"Cajero: {cajero}")
    if mesa_nombre:
        lineas.append(f"Cuenta: {mesa_nombre}")
    if cliente_nombre:
        lineas.append(f"Cliente: {cliente_nombre[:23]}")
        if cliente_identificacion:
            lineas.append(f"ID/NIT:  {cliente_identificacion[:23]}")
    if direccion_domicilio:
        lineas.append(f"Dir: {direccion_domicilio[:27]}")
    if domiciliario:
        lineas.append(f"Domiciliario: {domiciliario[:18]}")

    lineas.append("-" * ANCHO)
    lineas.append("CANT PRODUCTO             TOTAL")
    lineas.append("-" * ANCHO)

    for it in items:
        cant = int(it["cantidad"])
        nom = str(it["nombre"])
        precio_linea = float(it["precio"]) * cant
        izq = f"{cant:<3} {nom[:18]}"
        der = f"${precio_linea:,.0f}"
        lineas.append(_linea_par(izq, der))
        if it.get("nota"):
            lineas.append(f"    * {str(it['nota'])[:26]}")

    lineas.append("-" * ANCHO)
    lineas.append(_linea_par("Subtotal:", f"${subtotal:,.0f}"))
    if descuento and float(descuento) > 0:
        lineas.append(_linea_par("Descuento:", f"-${float(descuento):,.0f}"))
    if valor_domicilio and float(valor_domicilio) > 0:
        lineas.append(_linea_par("Domicilio:", f"${float(valor_domicilio):,.0f}"))
    if propina and float(propina) > 0:
        lineas.append(_linea_par("Propina volunt.:", f"${float(propina):,.0f}"))
    if iva_calculado and float(iva_calculado) > 0:
        lineas.append(_linea_par("IVA incluido:", f"${float(iva_calculado):,.0f}"))

    lineas.append("=" * ANCHO)
    lineas.append(_linea_par("TOTAL A PAGAR:", f"${total_final:,.0f}"))
    lineas.append("=" * ANCHO)

    if es_cortesia:
        lineas.append(_centrar("*** CORTESIA ***"))
        if autorizado_por:
            lineas.append(f"Autorizado por: {autorizado_por}")
    elif metodo_pago == "Mixto" and pagos_mixtos:
        lineas.append("Pago Mixto:")
        for mp, val in pagos_mixtos:
            lineas.append(_linea_par(f"  - {mp}:", f"${float(val):,.0f}"))
    else:
        lineas.append(_linea_par("Metodo de Pago:", metodo_pago))

    if monto_recibido and float(monto_recibido) > 0:
        lineas.append(_linea_par("Recibido:", f"${float(monto_recibido):,.0f}"))
        lineas.append(_linea_par("Vueltas / Cambio:", f"${max(0.0, float(cambio or 0)):,.0f}"))

    lineas.append("-" * ANCHO)
    lineas.append(_centrar("Doc. interno no valido como"))
    lineas.append(_centrar("factura electronica"))
    lineas.append("")
    lineas.append(_centrar(mensaje_pie))
    lineas.append("=" * ANCHO)
    return "\n".join(lineas) + "\n"


def generar_texto_comanda(config, mesa, items_nuevos, usuario=""):
    """Genera comanda de barra o cocina SIN precios, destacando cantidades y notas."""
    hora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    lineas = [
        "=" * ANCHO,
        _centrar("*** COMANDA BAR / COCINA ***"),
        "=" * ANCHO,
        f"CUENTA:  {mesa['nombre'].upper()}",
        f"HORA:    {hora}",
    ]
    if mesa.get("mesero"):
        lineas.append(f"MESERO:  {mesa['mesero']}")
    elif usuario:
        lineas.append(f"ATENDIO: {usuario}")
    if mesa.get("cliente_nombre"):
        lineas.append(f"CLIENTE: {mesa['cliente_nombre']}")
    if mesa.get("tipo") == "Domicilio":
        lineas.append("*** PEDIDO DOMICILIO ***")
        if mesa.get("direccion"):
            lineas.append(f"DIR: {mesa['direccion'][:27]}")

    lineas.append("-" * ANCHO)
    lineas.append("CANT  PRODUCTO")
    lineas.append("-" * ANCHO)

    for item in items_nuevos:
        # item puede ser tupla (id, nombre, cantidad, nota) o dict
        if isinstance(item, dict):
            nombre = item["nombre"]
            cant = item["cantidad"]
            nota = item.get("nota", "")
        else:
            _id, nombre, cant, nota = item
        lineas.append(f"[ {int(cant)}x ] {str(nombre).upper()[:24]}")
        if nota:
            lineas.append(f"   >> NOTA: {nota}")

    lineas.append("=" * ANCHO)
    return "\n".join(lineas) + "\n"


def generar_texto_precuenta(config, mesa, items, propina_pct=10.0):
    """Genera pre-cuenta para llevar a la mesa antes de cobrar, con propina voluntaria sugerida."""
    cfg = config or {}
    nombre_empresa = (cfg.get("nombre_empresa") or "MI NEGOCIO").upper()
    hora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    subtotal = sum(float(it["precio"]) * int(it["cantidad"]) for it in items)
    dom = float(mesa.get("costo_domicilio") or 0.0)
    propina_sug = round(subtotal * (float(propina_pct) / 100.0)) if propina_pct and mesa.get("tipo") != "Domicilio" else 0.0
    total_sin_propina = subtotal + dom
    total_con_propina = subtotal + dom + propina_sug

    lineas = [
        "=" * ANCHO,
        _centrar(nombre_empresa),
        _centrar("*** PRE-CUENTA DE CONSUMO ***"),
        "=" * ANCHO,
        f"Cuenta: {mesa['nombre']}",
        f"Fecha:  {hora}",
    ]
    if mesa.get("cliente_nombre"):
        lineas.append(f"Cliente: {mesa['cliente_nombre']}")
    if mesa.get("mesero"):
        lineas.append(f"Mesero:  {mesa['mesero']}")
    lineas.append("-" * ANCHO)
    lineas.append("CANT PRODUCTO             TOTAL")
    lineas.append("-" * ANCHO)

    for it in items:
        cant = int(it["cantidad"])
        tot = float(it["precio"]) * cant
        lineas.append(_linea_par(f"{cant:<3} {str(it['nombre'])[:18]}", f"${tot:,.0f}"))

    lineas.append("-" * ANCHO)
    lineas.append(_linea_par("Subtotal Consumo:", f"${subtotal:,.0f}"))
    if dom > 0:
        lineas.append(_linea_par("Valor Domicilio:", f"${dom:,.0f}"))
    if propina_sug > 0:
        lineas.append(_linea_par(f"Propina sug. ({propina_pct:.0f}%):", f"${propina_sug:,.0f}"))
        lineas.append("=" * ANCHO)
        lineas.append(_linea_par("TOTAL SIN PROPINA:", f"${total_sin_propina:,.0f}"))
        lineas.append(_linea_par("TOTAL CON PROPINA:", f"${total_con_propina:,.0f}"))
        lineas.append("=" * ANCHO)
        lineas.append(_centrar("La propina es voluntaria."))
    else:
        lineas.append("=" * ANCHO)
        lineas.append(_linea_par("TOTAL A PAGAR:", f"${total_sin_propina:,.0f}"))
        lineas.append("=" * ANCHO)

    lineas.append(_centrar("No valido como factura"))
    lineas.append("=" * ANCHO)
    return "\n".join(lineas) + "\n"


def desglose_productos(productos):
    lineas = ["-" * ANCHO, "DESGLOSE POR PRODUCTO"]
    vendidas = gratis = 0
    importe = 0
    for nombre, codigo, cantidad, cortesia, total in productos:
        etiqueta = f"{nombre} [{codigo}]" if codigo else nombre
        lineas.extend(textwrap.wrap(etiqueta, ANCHO))
        lineas.append(_linea_par(f"  {cantidad} uds", f"${total:,.0f}"))
        if cortesia:
            lineas.append(f"  Cortesia: {cortesia} uds")
        vendidas += cantidad
        gratis += cortesia
        importe += total
    if not productos:
        lineas.append("Sin ventas en este periodo.")
    lineas.extend(["-" * ANCHO, _linea_par("Referencias:", len(productos)),
                   _linea_par("Unidades vendidas:", vendidas),
                   _linea_par("Uds. de cortesia:", gratis),
                   _linea_par("TOTAL VENTAS:", f"${importe:,.0f}")])
    return lineas


def generar_texto_cierre_turno(config, resumen, cierre_real=None, incluir_utilidad=True):
    """Genera reporte completo de cierre de turno (ideal para térmica o WhatsApp al dueño)."""
    cfg = config or {}
    nombre_empresa = (cfg.get("nombre_empresa") or "MI NEGOCIO").upper()
    ahora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    esperado = (
        float(resumen["cierre_esperado"])
        if resumen.get("estado") == "Cerrado" and resumen.get("cierre_esperado") is not None
        else float(resumen.get("esperado_efectivo", 0.0))
    )
    real = float(cierre_real) if cierre_real is not None else resumen.get("cierre_real")
    diferencia = (
        float(resumen["diferencia"])
        if (cierre_real is None and resumen.get("estado") == "Cerrado" and resumen.get("diferencia") is not None)
        else ((float(real) - esperado) if real is not None else resumen.get("diferencia"))
    )

    lineas = [
        "=" * ANCHO,
        _centrar(nombre_empresa),
        _centrar(f"CIERRE DE TURNO #{resumen.get('turno_id', '')}"),
        "=" * ANCHO,
        f"Cajero:   {resumen.get('cajero', 'Admin')}",
        f"Apertura: {str(resumen.get('fecha_apertura', ''))[:16]}",
        f"Cierre:   {str(resumen.get('fecha_cierre') or ahora)[:16]}",
        "-" * ANCHO,
        _linea_par("Ventas Totales:", f"${resumen.get('total_ventas', 0):,.0f}"),
        _linea_par("Tickets/Cuentas:", str(resumen.get("transacciones", 0))),
        "-" * ANCHO,
        "DESGLOSE POR MEDIO DE PAGO:",
        _linea_par("  Efectivo:", f"${resumen.get('efectivo', 0):,.0f}"),
        _linea_par("  Nequi:", f"${resumen.get('nequi', 0):,.0f}"),
        _linea_par("  Daviplata:", f"${resumen.get('daviplata', 0):,.0f}"),
        _linea_par("  Transferencia:", f"${resumen.get('transferencia', 0):,.0f}"),
        _linea_par("  Datafono:", f"${resumen.get('datafono', 0):,.0f}"),
        _linea_par("  Fiado (Credito):", f"${resumen.get('fiado', 0):,.0f}"),
    ]
    if resumen.get("otros", 0) > 0:
        lineas.append(_linea_par("  Otros:", f"${resumen.get('otros', 0):,.0f}"))

    lineas.append("-" * ANCHO)
    lineas.append("ARQUEO DE EFECTIVO EN CAJA:")
    lineas.append(_linea_par("  Base apertura:", f"${resumen.get('apertura', 0):,.0f}"))
    lineas.append(_linea_par("  + Ventas efectivo:", f"${resumen.get('efectivo', 0):,.0f}"))
    if resumen.get("ingresos_extra_efectivo", 0) > 0:
        lineas.append(_linea_par("  + Ingresos/Abonos:", f"${resumen.get('ingresos_extra_efectivo', 0):,.0f}"))
    lineas.append(_linea_par("  - Gastos/Salidas:", f"-${resumen.get('egresos_efectivo', 0):,.0f}"))
    lineas.append(_linea_par("  ESPERADO CAJA:", f"${esperado:,.0f}"))

    if real is not None:
        lineas.append(_linea_par("  CONTADO REAL:", f"${float(real):,.0f}"))
        if diferencia is not None:
            if abs(float(diferencia)) < 1:
                estado_dif = "CUADRADA ($0)"
            elif float(diferencia) < 0:
                estado_dif = f"FALTANTE -${abs(float(diferencia)):,.0f}"
            else:
                estado_dif = f"SOBRANTE +${float(diferencia):,.0f}"
            lineas.append(_linea_par("  DIFERENCIA:", estado_dif))

    lineas.append("-" * ANCHO)
    lineas.append(_linea_par("Propinas turno:", f"${resumen.get('propinas', 0):,.0f}"))
    lineas.append(_linea_par("Descuentos:", f"${resumen.get('descuentos', 0):,.0f}"))
    lineas.append(_linea_par("Cortesias:", str(resumen.get("cortesias", 0))))
    if incluir_utilidad:
        lineas.append(_linea_par("UTILIDAD EST.:", f"${resumen.get('utilidad', 0):,.0f}"))

    lineas.extend(desglose_productos(resumen.get("productos_turno") or []))
    lineas.append("=" * ANCHO)
    return "\n".join(lineas) + "\n"


def abrir_whatsapp(telefono, texto):
    """Abre WhatsApp Web / Desktop con el mensaje precargado, asumiendo +57 (Colombia) si no tiene código."""
    tel = "".join(c for c in (telefono or "") if c.isdigit() or c == "+")
    if not tel:
        return False
    if not tel.startswith("+"):
        if len(tel) == 10 and tel.startswith("3"):
            tel = "+57" + tel
        else:
            tel = "+57" + tel
    tel_wa = tel.lstrip("+")
    url = f"https://wa.me/{tel_wa}?text={urllib.parse.quote(texto)}"
    webbrowser.open(url)
    return True
