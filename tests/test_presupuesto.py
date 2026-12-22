import pytest

from metrado import calcular_metricas, validar_medidas
from presupuesto import RespuestaIAInvalida, aplica, calcular_presupuesto, precio_ajustado

INSUMOS = [
    {"codigo": "CEMENTO", "categoria": "Material Base", "nombre": "Cemento", "unidad": "Bolsa",
     "precio_unitario": 80, "tipo_cambio_ref": 10, "sensibilidad_dolar": 0.5, "confianza": "alta", "fecha_precio": "2026-01-10"},
    {"codigo": "ALBANIL", "categoria": "Mano de Obra", "nombre": "Albañil", "unidad": "Día",
     "precio_unitario": 200, "tipo_cambio_ref": 10, "sensibilidad_dolar": 0, "confianza": "baja", "fecha_precio": "2026-03-01"},
    {"codigo": "TEJA", "categoria": "Acabado", "nombre": "Teja", "unidad": "m2",
     "precio_unitario": 50, "tipo_cambio_ref": 10, "sensibilidad_dolar": 0, "confianza": "media", "fecha_precio": "2026-02-01"},
]
PARTIDAS = [
    {"codigo": "CONTRAPISO", "nombre": "Contrapiso", "unidad": "m2", "metrica": "area_planta", "factor": 1,
     "condicion": "", "componentes": [{"insumo": "CEMENTO", "cantidad": 0.25}, {"insumo": "ALBANIL", "cantidad": 0.05}]},
    {"codigo": "TEJA", "nombre": "Cubierta de teja", "unidad": "m2", "metrica": "area_cubierta", "factor": 1,
     "condicion": "tipo_cubierta=teja", "componentes": [{"insumo": "TEJA", "cantidad": 1}]},
    {"codigo": "LOSA", "nombre": "Losa", "unidad": "m2", "metrica": "area_cubierta", "factor": 1,
     "condicion": "tipo_cubierta=losa", "componentes": [{"insumo": "CEMENTO", "cantidad": 5}]},
]
MEDIDAS = {"area_planta_m2": 100, "plantas": 1, "altura_muros_m": 2.5, "perimetro_exterior_m": 40,
           "muros_interiores_m": 20, "puertas_exteriores": 1, "puertas_interiores": 2, "ventanas": 4,
           "area_ventanas_m2": 6, "banos": 1, "dormitorios": 2, "cocinas": 1, "largo_m": 10, "ancho_m": 10,
           "tipo_muro": "ladrillo_6h", "tipo_cubierta": "teja"}


def calcular(medidas=None, **opciones):
    medidas, _ = validar_medidas(medidas or MEDIDAS)
    return calcular_presupuesto(INSUMOS, PARTIDAS, calcular_metricas(medidas, {"factor_cubierta": 1}), medidas, **opciones)


def test_cantidades_salen_de_medidas_por_rendimientos():
    resultado = calcular()
    cantidades = {item["codigo"]: item["cantidad"] for item in resultado["detalle"]}
    assert cantidades == {"CEMENTO": 25, "ALBANIL": 5, "TEJA": 100}
    assert (resultado["materiales"], resultado["mano_obra"], resultado["acabados"]) == (2000, 1000, 5000)
    assert [partida["codigo"] for partida in resultado["partidas"]] == ["CONTRAPISO", "TEJA"]
    assert resultado["partidas"][0]["precio_unitario"] == 30


def test_la_condicion_elige_la_partida_que_corresponde():
    resultado = calcular({**MEDIDAS, "tipo_cubierta": "losa"})
    assert [partida["codigo"] for partida in resultado["partidas"]] == ["CONTRAPISO", "LOSA"]
    assert aplica({"condicion": "tipo_muro=adobito"}, {"tipo_muro": "adobito"})
    assert not aplica({"condicion": "tipo_muro=adobito"}, {"tipo_muro": "ladrillo_6h"})


def test_mismas_medidas_dan_el_mismo_presupuesto():
    assert calcular(tipo_cambio={"paralelo": 12}) == calcular(tipo_cambio={"paralelo": 12})


def test_cargas_de_mano_de_obra_y_herramientas():
    resultado = calcular(parametros={"cargas_sociales_pct": 55, "iva_mano_obra_pct": 14.94, "herramientas_pct": 5})
    # 1000 de jornales + 550 de cargas + 14.94 % de IVA sobre 1550; herramientas 5 % del total de mano de obra.
    assert resultado["mano_obra"] == 1000 + 550 + 231.57
    assert resultado["equipo"] == 89.08
    # La suma de las partidas coincide con el costo directo.
    assert round(sum(partida["subtotal"] for partida in resultado["partidas"]), 2) == resultado["costo_directo"]


def test_costos_indirectos_se_acumulan_en_orden():
    resultado = calcular(tipo_cambio={"paralelo": 10}, parametros={"gastos_generales_pct": 10, "utilidad_pct": 10, "impuestos_pct": 3.09})
    assert resultado["costo_directo"] == 8000
    assert [indirecto["monto"] for indirecto in resultado["indirectos"]] == [800, 880, 299.11]
    assert resultado["total"] == 9979.11
    assert resultado["total_usd"] == 997.91
    assert resultado["costo_m2"] == 99.79


def test_sin_parametros_el_total_es_el_costo_directo():
    resultado = calcular()
    assert resultado["total"] == resultado["costo_directo"] == 8000
    assert resultado["indirectos"] == [] and resultado["total_usd"] is None and resultado["mercado"] is None


@pytest.mark.parametrize("cuadrilla, semanas", [(1, 1), (5, 1)])
def test_plazo_sale_de_los_jornales(cuadrilla, semanas):
    resultado = calcular(parametros={"cuadrilla_trabajadores": cuadrilla, "dias_por_semana": 5})
    assert resultado["jornales"] == 5 and resultado["tiempo"] == semanas


def test_plazo_crece_con_la_obra():
    grande = calcular({**MEDIDAS, "area_planta_m2": 1000, "largo_m": 40, "ancho_m": 25}, parametros={"cuadrilla_trabajadores": 1, "dias_por_semana": 5})
    assert grande["jornales"] == 50 and grande["tiempo"] == 10


def test_confianza_pondera_por_importe():
    confianza = calcular()["confianza"]
    assert (confianza["alta"], confianza["media"], confianza["baja"]) == (25, 62.5, 12.5)
    assert confianza["principales_sin_verificar"] == ["Albañil"]


@pytest.mark.parametrize("paralelo, estado", [(10, "dentro"), (1, "encima"), (100, "debajo")])
def test_compara_con_el_mercado(paralelo, estado):
    resultado = calcular(tipo_cambio={"paralelo": paralelo}, parametros={"mercado_usd_m2_min": 5, "mercado_usd_m2_max": 10})
    assert resultado["mercado"]["estado"] == estado


def test_sin_partidas_aplicables_no_hay_presupuesto():
    medidas, _ = validar_medidas(MEDIDAS)
    with pytest.raises(RespuestaIAInvalida):
        calcular_presupuesto(INSUMOS, PARTIDAS[2:], calcular_metricas(medidas), medidas)


def test_precio_se_ajusta_solo_en_la_parte_ligada_al_dolar():
    item = {"precio_unitario": 100, "tipo_cambio_ref": 10, "sensibilidad_dolar": 0.5}
    assert precio_ajustado(item, 12) == 110
    assert precio_ajustado(item, 8) == 90
    assert precio_ajustado(item, None) == 100
    assert precio_ajustado({**item, "sensibilidad_dolar": 1}, 12) == 120
