"""Lógica de cálculo del presupuesto (sin Flask ni IA)."""
import json
import math

M2_POR_SEMANA = 15
CATEGORIAS = {
    "Material Base": "materiales",
    "Mano de Obra": "mano_obra",
    "Acabado": "acabados",
}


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


def calcular_presupuesto(catalogo, area_m2, cantidades):
    """Cruza las cantidades de la IA con los precios del catálogo."""
    totales = {clave: 0.0 for clave in CATEGORIAS.values()}
    detalle = []

    for item in catalogo:
        cantidad = round(cantidades.get(item["id"], 0), 2)
        clave = CATEGORIAS.get(item["categoria"])
        if cantidad <= 0 or clave is None:
            continue
        precio = float(item["precio_unitario"])
        subtotal = round(cantidad * precio, 2)
        totales[clave] += subtotal
        detalle.append({
            "categoria": item["categoria"],
            "nombre": item["nombre"],
            "unidad": item["unidad"],
            "cantidad": cantidad,
            "precio_unitario": precio,
            "subtotal": subtotal,
        })

    if not detalle:
        raise RespuestaIAInvalida("La IA no identificó ningún ítem del catálogo en la imagen")

    totales = {clave: round(valor, 2) for clave, valor in totales.items()}
    return {
        **totales,
        "total": round(sum(totales.values()), 2),
        "area_m2": round(area_m2, 2),
        "tiempo": max(1, math.ceil(area_m2 / M2_POR_SEMANA)),
        "detalle": detalle,
    }
