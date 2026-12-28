"""
Lógica de cálculo de impuestos y rótulos fiscales por país.
No genera folios o CUFE simulados de autoridades fiscales; emite comprobantes internos locales.
"""

# Tasas de IVA / Impoconsumo referenciales (opcional, configurable a futuro)
TASAS_IVA = {
    "Chile": 0.19,
    "Colombia": 0.0,  # En estancos/bares locales los precios son finales; evitar IVA falso sin régimen configurado
    "Colombia (IVA 19%)": 0.19,
    "Colombia (Impoconsumo 8%)": 0.08,
    "México": 0.16,
    "Argentina": 0.21,
}

LABELS_ID_FISCAL = {
    "Chile": "RUT del Cliente",
    "Colombia": "Cédula / NIT",
    "Colombia (IVA 19%)": "Cédula / NIT",
    "Colombia (Impoconsumo 8%)": "Cédula / NIT",
    "México": "RFC del Cliente",
    "Argentina": "CUIT del Cliente",
}

LABELS_ID_CORTO = {
    "Chile": "RUT",
    "Colombia": "CC/NIT",
    "Colombia (IVA 19%)": "CC/NIT",
    "Colombia (Impoconsumo 8%)": "CC/NIT",
    "México": "RFC",
    "Argentina": "CUIT",
}

LABELS_IVA_TICKET = {
    "Chile": "IVA (19%)",
    "Colombia": "Impuesto",
    "Colombia (IVA 19%)": "IVA (19%)",
    "Colombia (Impoconsumo 8%)": "Impoconsumo (8%)",
    "México": "IVA (16%)",
    "Argentina": "IVA (21%)",
}


def calcular_impuestos(total, pais):
    """
    Calcula el impuesto incluido en el total según el país/régimen seleccionado.
    Retorna (neto, impuesto_calculado, tasa).
    """
    tasa = TASAS_IVA.get(pais, 0.0)
    if tasa > 0:
        neto = total / (1 + tasa)
        iva = total - neto
        return neto, iva, tasa
    return total, 0.0, 0.0


def generar_codigo_fiscal(pais, total):
    """
    Retorna rótulo interno honesto (sin simular CUFE/folios DIAN/SII/SAT).
    """
    return "Comprobante Interno de Consumo", ""


def obtener_label_id_fiscal(pais):
    """Retorna la etiqueta del campo de identificación fiscal según el país."""
    return LABELS_ID_FISCAL.get(pais, "Cédula / NIT")


def obtener_label_id_corto(pais):
    """Retorna la etiqueta corta del ID fiscal (para tickets)."""
    return LABELS_ID_CORTO.get(pais, "ID")


def obtener_label_iva_ticket(pais):
    """Retorna la etiqueta del impuesto para el ticket."""
    return LABELS_IVA_TICKET.get(pais, "Impuesto")
