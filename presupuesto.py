"""Lógica de cálculo del presupuesto (sin Flask ni IA)."""
import json
import math

M2_POR_SEMANA = 15
CATEGORIAS = {
    "Material Base": "materiales",
    "Mano de Obra": "mano_obra",
    "Acabado": "acabados",
    "Instalaciones": "instalaciones",
}
# Se aplican en este orden, cada uno sobre el subtotal acumulado.
INDIRECTOS = (
    ("gastos_generales_pct", "Gastos generales"),
    ("utilidad_pct", "Utilidad"),
    ("impuestos_pct", "Impuestos (IT)"),
)


class RespuestaIAInvalida(ValueError):
    """La IA devolvió algo que no se puede convertir en un presupuesto."""


def _numero(valor):
    """Convierte a float; devuelve None si no es un número finito."""
    if isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


def interpretar_respuesta(texto):
    """Convierte el texto de la IA en (area_m2, {id_item: cantidad})."""
    texto = (texto or "").strip()
    if texto.startswith("```"):
        texto = texto.strip("`").strip()
        if texto.lower().startswith("json"):
            texto = texto[4:]
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as error:
        raise RespuestaIAInvalida("La IA no devolvió un JSON válido") from error

    if not isinstance(datos, dict) or not isinstance(datos.get("items"), list):
        raise RespuestaIAInvalida("La respuesta de la IA no tiene el formato esperado")

    area = _numero(datos.get("area_m2"))
    if area is None or area <= 0:
        raise RespuestaIAInvalida("La IA no pudo estimar los metros cuadrados")

    cantidades = {}
    for item in datos["items"]:
        if not isinstance(item, dict):
            continue
        item_id = _numero(item.get("id"))
        cantidad = _numero(item.get("cantidad"))
        if item_id is None or not item_id.is_integer() or cantidad is None or cantidad <= 0:
            continue
        cantidades[int(item_id)] = cantidades.get(int(item_id), 0) + cantidad

    return area, cantidades


def precio_ajustado(item, paralelo):
    """Precio de hoy: la parte del precio ligada al dólar se mueve con la cotización."""
    precio = float(item["precio_unitario"])
    referencia = float(item.get("tipo_cambio_ref") or 0)
    sensibilidad = float(item.get("sensibilidad_dolar") or 0)
    if not paralelo or referencia <= 0:
        return round(precio, 2)
    return round(precio * (1 + sensibilidad * (paralelo / referencia - 1)), 2)


def calcular_presupuesto(catalogo, area_m2, cantidades, tipo_cambio=None, parametros=None):
    """Cruza las cantidades de la IA con los precios del catálogo.

    tipo_cambio: diccionario con "paralelo" (Bs por USD); sin él no se ajustan precios.
    parametros: porcentajes de costos indirectos por clave (ver INDIRECTOS).
    """
    paralelo = (tipo_cambio or {}).get("paralelo")
    parametros = parametros or {}
    totales = {clave: 0.0 for clave in CATEGORIAS.values()}
    detalle = []

    for item in catalogo:
        cantidad = round(cantidades.get(item["id"], 0), 2)
        clave = CATEGORIAS.get(item["categoria"])
        if cantidad <= 0 or clave is None:
            continue
        precio = precio_ajustado(item, paralelo)
        subtotal = round(cantidad * precio, 2)
        totales[clave] += subtotal
        detalle.append({
            "categoria": item["categoria"],
            "nombre": item["nombre"],
            "unidad": item["unidad"],
            "cantidad": cantidad,
            "precio_unitario": precio,
            "precio_base": float(item["precio_unitario"]),
            "fuente": item.get("fuente"),
            "fecha_precio": item.get("fecha_precio"),
            "subtotal": subtotal,
        })

    if not detalle:
        raise RespuestaIAInvalida("La IA no identificó ningún ítem del catálogo en la imagen")

    totales = {clave: round(valor, 2) for clave, valor in totales.items()}
    costo_directo = round(sum(totales.values()), 2)

    total = costo_directo
    indirectos = []
    for clave, nombre in INDIRECTOS:
        porcentaje = float(parametros.get(clave) or 0)
        if porcentaje <= 0:
            continue
        monto = round(total * porcentaje / 100, 2)
        total = round(total + monto, 2)
        indirectos.append({"nombre": nombre, "porcentaje": porcentaje, "monto": monto})

    area_m2 = round(area_m2, 2)
    fechas = [item["fecha_precio"] for item in detalle if item["fecha_precio"]]
    return {
        **totales,
        "costo_directo": costo_directo,
        "indirectos": indirectos,
        "total_indirectos": round(total - costo_directo, 2),
        "total": total,
        "total_usd": round(total / paralelo, 2) if paralelo else None,
        "costo_m2": round(total / area_m2, 2),
        "costo_m2_usd": round(total / area_m2 / paralelo, 2) if paralelo else None,
        "tipo_cambio": tipo_cambio,
        "precios_desde": min(fechas) if fechas else None,
        "area_m2": area_m2,
        "tiempo": max(1, math.ceil(area_m2 / M2_POR_SEMANA)),
        "detalle": detalle,
    }
