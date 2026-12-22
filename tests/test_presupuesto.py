import json

import pytest

from presupuesto import RespuestaIAInvalida, calcular_presupuesto, interpretar_respuesta, precio_ajustado

CATALOGO = [
    {"id": 1, "categoria": "Material Base", "nombre": "Cemento", "unidad": "Bolsa", "precio_unitario": 66.5},
    {"id": 2, "categoria": "Acabado", "nombre": "Cerámica", "unidad": "m2", "precio_unitario": 75},
    {"id": 3, "categoria": "Mano de Obra", "nombre": "Albañil", "unidad": "Día", "precio_unitario": 240},
]


def respuesta(area=90, items=()):
    return json.dumps({"area_m2": area, "items": list(items)})


def test_calcula_totales_por_categoria():
    area, cantidades = interpretar_respuesta(respuesta(items=[
        {"id": 1, "cantidad": 100}, {"id": 2, "cantidad": 90}, {"id": 3, "cantidad": 30},
    ]))
    resultado = calcular_presupuesto(CATALOGO, area, cantidades)
    assert resultado["materiales"] == 6650
    assert resultado["acabados"] == 6750
    assert resultado["mano_obra"] == 7200
    assert resultado["total"] == 20600
    assert resultado["tiempo"] == 6
    assert len(resultado["detalle"]) == 3


def test_acepta_ids_y_cantidades_como_texto():
    _, cantidades = interpretar_respuesta(respuesta(items=[{"id": "1", "cantidad": "10"}]))
    assert cantidades == {1: 10}


def test_acepta_json_dentro_de_bloque_markdown():
    texto = "```json\n" + respuesta(items=[{"id": 1, "cantidad": 2}]) + "\n```"
    assert interpretar_respuesta(texto) == (90, {1: 2})


def test_descarta_cantidades_invalidas_y_suma_repetidos():
    _, cantidades = interpretar_respuesta(respuesta(items=[
        {"id": 1, "cantidad": -50},
        {"id": 2, "cantidad": "mucho"},
        {"id": 2.5, "cantidad": 3},
        {"id": 3, "cantidad": 4},
        {"id": 3, "cantidad": 6},
        "basura",
    ]))
    assert cantidades == {3: 10}


@pytest.mark.parametrize("texto", ["", "no es json", "[]", '{"items": []}', '{"area_m2": 0, "items": []}'])
def test_rechaza_respuestas_sin_formato(texto):
    with pytest.raises(RespuestaIAInvalida):
        interpretar_respuesta(texto)


def test_rechaza_presupuesto_sin_items_del_catalogo():
    with pytest.raises(RespuestaIAInvalida):
        calcular_presupuesto(CATALOGO, 90, {999: 5})


def test_subtotal_coincide_con_la_cantidad_mostrada():
    item = calcular_presupuesto(CATALOGO, 90, {1: 10.126})["detalle"][0]
    assert item["cantidad"] == 10.13
    assert item["subtotal"] == round(10.13 * 66.5, 2)


@pytest.mark.parametrize("area, semanas", [(1, 1), (15, 1), (16, 2), (150, 10)])
def test_tiempo_es_una_semana_cada_15_m2(area, semanas):
    assert calcular_presupuesto(CATALOGO, area, {1: 1})["tiempo"] == semanas


def test_precio_se_ajusta_solo_en_la_parte_ligada_al_dolar():
    item = {"precio_unitario": 100, "tipo_cambio_ref": 10, "sensibilidad_dolar": 0.5}
    assert precio_ajustado(item, 12) == 110
    assert precio_ajustado(item, 8) == 90
    assert precio_ajustado(item, 10) == 100
    assert precio_ajustado(item, None) == 100
    assert precio_ajustado({**item, "sensibilidad_dolar": 0}, 12) == 100
    assert precio_ajustado({**item, "sensibilidad_dolar": 1}, 12) == 120


def test_costos_indirectos_se_acumulan_en_orden():
    resultado = calcular_presupuesto(
        CATALOGO, 50, {1: 100},
        tipo_cambio={"paralelo": 10},
        parametros={"gastos_generales_pct": 10, "utilidad_pct": 10, "impuestos_pct": 3.09},
    )
    assert resultado["costo_directo"] == 6650
    assert [indirecto["monto"] for indirecto in resultado["indirectos"]] == [665, 731.5, 248.64]
    assert resultado["total"] == 8295.14
    assert resultado["total_indirectos"] == 1645.14
    assert resultado["total_usd"] == 829.51
    assert resultado["costo_m2"] == 165.9


def test_sin_parametros_el_total_es_el_costo_directo():
    resultado = calcular_presupuesto(CATALOGO, 50, {1: 100})
    assert resultado["total"] == resultado["costo_directo"] == 6650
    assert resultado["indirectos"] == [] and resultado["total_usd"] is None
