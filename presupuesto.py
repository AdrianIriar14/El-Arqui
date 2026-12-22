"""Cálculo del presupuesto: partidas × rendimientos × precios (sin Flask ni IA)."""
import math

from metrado import RespuestaIAInvalida  # noqa: F401  (se reexporta para app.py)

CATEGORIAS = {
    "Material Base": "materiales",
    "Mano de Obra": "mano_obra",
    "Equipo": "equipo",
    "Acabado": "acabados",
    "Instalaciones": "instalaciones",
}
# Se aplican en este orden, cada uno sobre el subtotal acumulado.
INDIRECTOS = (
    ("gastos_generales_pct", "Gastos generales"),
    ("utilidad_pct", "Utilidad"),
    ("impuestos_pct", "Impuestos (IT)"),
)
NIVELES_CONFIANZA = ("alta", "media", "baja")


def _pct(parametros, clave):
    return float(parametros.get(clave) or 0) / 100


def precio_ajustado(item, paralelo):
    """Precio de hoy: la parte del precio ligada al dólar se mueve con la cotización."""
    precio = float(item["precio_unitario"])
    referencia = float(item.get("tipo_cambio_ref") or 0)
    sensibilidad = float(item.get("sensibilidad_dolar") or 0)
    if not paralelo or referencia <= 0:
        return round(precio, 2)
    return round(precio * (1 + sensibilidad * (paralelo / referencia - 1)), 2)


def aplica(partida, medidas):
    """Una partida con condición "campo=valor" solo se usa si la medida coincide."""
    condicion = (partida.get("condicion") or "").strip()
    if not condicion:
        return True
    campo, _, valor = condicion.partition("=")
    return str(medidas.get(campo.strip())) == valor.strip()


def calcular_presupuesto(insumos, partidas, metricas, medidas, tipo_cambio=None, parametros=None):
    """Calcula cantidades y costos de cada partida aplicable.

    insumos: filas del catálogo (codigo, categoria, nombre, unidad, precio_unitario, ...).
    partidas: [{codigo, nombre, unidad, metrica, factor, condicion, fuente,
                componentes: [{insumo, cantidad}]}]; cantidad = consumo por unidad de partida.
    metricas: salida de metrado.calcular_metricas.
    tipo_cambio: {"paralelo": Bs por USD, ...}; sin él no se ajustan precios.
    parametros: valores de db/parametros.csv.
    """
    paralelo = (tipo_cambio or {}).get("paralelo")
    parametros = parametros or {}
    por_codigo = {insumo["codigo"]: insumo for insumo in insumos}
    precios = {codigo: precio_ajustado(insumo, paralelo) for codigo, insumo in por_codigo.items()}
    cargas, iva, herramientas = (_pct(parametros, clave) for clave in ("cargas_sociales_pct", "iva_mano_obra_pct", "herramientas_pct"))
    factor_mano_obra = (1 + cargas) * (1 + iva) * (1 + herramientas)

    consumos = {}
    detalle_partidas = []
    for partida in partidas:
        if not aplica(partida, medidas):
            continue
        cantidad = round(float(metricas.get(partida["metrica"], 0)) * float(partida["factor"]), 2)
        if cantidad <= 0:
            continue
        costo = 0.0
        for componente in partida["componentes"]:
            insumo = por_codigo.get(componente["insumo"])
            if insumo is None:
                continue
            consumo = cantidad * float(componente["cantidad"])
            consumos[insumo["codigo"]] = consumos.get(insumo["codigo"], 0) + consumo
            factor = factor_mano_obra if insumo["categoria"] == "Mano de Obra" else 1
            costo += consumo * precios[insumo["codigo"]] * factor
        detalle_partidas.append({
            "codigo": partida["codigo"],
            "nombre": partida["nombre"],
            "unidad": partida["unidad"],
            "cantidad": cantidad,
            "precio_unitario": round(costo / cantidad, 2),
            "subtotal": round(costo, 2),
            "fuente": partida.get("fuente"),
        })
    if not detalle_partidas:
        raise RespuestaIAInvalida("No se pudo calcular ninguna partida con las medidas detectadas")

    totales = {clave: 0.0 for clave in CATEGORIAS.values()}
    detalle = []
    jornales = 0.0
    por_confianza = {nivel: 0.0 for nivel in NIVELES_CONFIANZA}
    baja = []
    for insumo in insumos:
        cantidad = round(consumos.get(insumo["codigo"], 0), 2)
        clave = CATEGORIAS.get(insumo["categoria"])
        if cantidad <= 0 or clave is None:
            continue
        precio = precios[insumo["codigo"]]
        subtotal = round(cantidad * precio, 2)
        totales[clave] += subtotal
        confianza = insumo.get("confianza") if insumo.get("confianza") in NIVELES_CONFIANZA else "baja"
        por_confianza[confianza] += subtotal
        if confianza == "baja":
            baja.append((subtotal, insumo["nombre"]))
        if insumo["categoria"] == "Mano de Obra":
            jornales += cantidad
        detalle.append({
            "codigo": insumo["codigo"],
            "categoria": insumo["categoria"],
            "nombre": insumo["nombre"],
            "unidad": insumo["unidad"],
            "cantidad": cantidad,
            "precio_unitario": precio,
            "precio_base": float(insumo["precio_unitario"]),
            "fuente": insumo.get("fuente"),
            "fecha_precio": insumo.get("fecha_precio"),
            "confianza": confianza,
            "subtotal": subtotal,
        })

    # Cargas de la mano de obra según la estructura de los APU en Bolivia.
    mano_obra = round(totales["mano_obra"], 2)
    monto_cargas = round(mano_obra * cargas, 2)
    monto_iva = round((mano_obra + monto_cargas) * iva, 2)
    monto_herramientas = round((mano_obra + monto_cargas + monto_iva) * herramientas, 2)
    for categoria, nombre, porcentaje, monto in (
        ("Mano de Obra", "Cargas sociales", cargas, monto_cargas),
        ("Mano de Obra", "IVA de la mano de obra", iva, monto_iva),
        ("Equipo", "Herramientas menores", herramientas, monto_herramientas),
    ):
        if monto <= 0:
            continue
        totales[CATEGORIAS[categoria]] += monto
        detalle.append({
            "codigo": None, "categoria": categoria, "nombre": f"{nombre} ({porcentaje * 100:g} %)",
            "unidad": "Global", "cantidad": 1, "precio_unitario": monto, "precio_base": monto,
            "fuente": "db/parametros.csv", "fecha_precio": None, "confianza": None, "subtotal": monto,
        })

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

    area_m2 = round(float(metricas["area_construida"]), 2)
    cuadrilla = float(parametros.get("cuadrilla_trabajadores") or 5) * float(parametros.get("dias_por_semana") or 6)
    costo_m2_usd = round(total / area_m2 / paralelo, 2) if paralelo else None
    valorado = sum(por_confianza.values()) or 1
    fechas = [item["fecha_precio"] for item in detalle if item["fecha_precio"]]
    return {
        **totales,
        "costo_directo": costo_directo,
        "indirectos": indirectos,
        "total_indirectos": round(total - costo_directo, 2),
        "total": total,
        "total_usd": round(total / paralelo, 2) if paralelo else None,
        "costo_m2": round(total / area_m2, 2),
        "costo_m2_usd": costo_m2_usd,
        "tipo_cambio": tipo_cambio,
        "precios_desde": min(fechas) if fechas else None,
        "area_m2": area_m2,
        "jornales": round(jornales, 1),
        "tiempo": max(1, math.ceil(jornales / cuadrilla)),
        "confianza": {
            **{nivel: round(monto / valorado * 100, 1) for nivel, monto in por_confianza.items()},
            "principales_sin_verificar": [nombre for _, nombre in sorted(baja, reverse=True)[:5]],
        },
        "mercado": referencia_mercado(costo_m2_usd, parametros),
        "partidas": detalle_partidas,
        "detalle": detalle,
    }


def referencia_mercado(costo_m2_usd, parametros):
    """Compara el costo por m² con el rango de referencia de db/parametros.csv."""
    minimo = float(parametros.get("mercado_usd_m2_min") or 0)
    maximo = float(parametros.get("mercado_usd_m2_max") or 0)
    if not costo_m2_usd or not 0 < minimo <= maximo:
        return None
    estado = "debajo" if costo_m2_usd < minimo else "encima" if costo_m2_usd > maximo else "dentro"
    return {"minimo_usd_m2": minimo, "maximo_usd_m2": maximo, "estado": estado}
