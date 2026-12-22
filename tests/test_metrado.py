import json

import pytest

import metrado
from conftest import MEDIDAS
from metrado import RespuestaIAInvalida, calcular_metricas, interpretar_respuesta, validar_medidas


def medir(**cambios):
    return validar_medidas({**MEDIDAS, **cambios})


def test_medidas_coherentes_no_se_tocan():
    medidas, ajustes = medir()
    assert ajustes == []
    assert medidas["area_planta_m2"] == 100 and medidas["perimetro_exterior_m"] == 40
    assert medidas["fuente_medidas"] == "cotas" and medidas["tipo_cubierta"] == "teja"


def test_acepta_json_dentro_de_bloque_markdown():
    medidas, _ = interpretar_respuesta("```json\n" + json.dumps(MEDIDAS) + "\n```")
    assert medidas["area_planta_m2"] == 100


@pytest.mark.parametrize("texto", ["", "no es json", "[]", '{"es_construccion": false}', '{"area_planta_m2": 0}'])
def test_rechaza_respuestas_inutilizables(texto):
    with pytest.raises(RespuestaIAInvalida):
        interpretar_respuesta(texto)


@pytest.mark.parametrize("area", [3, 5000])
def test_rechaza_superficies_que_no_son_una_vivienda(area):
    with pytest.raises(RespuestaIAInvalida):
        medir(area_planta_m2=area, largo_m=0, ancho_m=0)


def test_superficie_mayor_que_largo_por_ancho_se_corrige():
    medidas, ajustes = medir(area_planta_m2=180)
    assert medidas["area_planta_m2"] == 100 and len(ajustes) == 1


def test_sin_superficie_se_usa_largo_por_ancho():
    medidas, ajustes = medir(area_planta_m2=None, largo_m=14.5, ancho_m=8)
    assert medidas["area_planta_m2"] == 116 and ajustes


def test_perimetro_imposible_se_reemplaza():
    medidas, ajustes = medir(perimetro_exterior_m=5)
    assert medidas["perimetro_exterior_m"] == 40 and ajustes


@pytest.mark.parametrize("campo, valor, esperado", [
    ("plantas", 9, 4), ("plantas", "dos", 1), ("banos", 0, 1), ("cocinas", 7, 3),
    ("tipo_muro", "piedra", "ladrillo_6h"), ("tipo_cubierta", "paja", "teja"),
    ("altura_muros_m", 12, 2.6), ("area_ventanas_m2", 0, 6),
])
def test_valores_fuera_de_rango_se_corrigen_y_se_informan(campo, valor, esperado):
    medidas, ajustes = medir(**{campo: valor})
    assert medidas[campo] == esperado and ajustes


def test_metricas_de_la_vivienda():
    medidas, _ = medir()
    metricas = calcular_metricas(medidas)
    # Aberturas exteriores: 6.11 m² de ventanas + 1 puerta de 0.9 x 2.1 = 8 m².
    assert metricas["area_muros"] == round(60 * 2.5 - 8 - 2 * 1.68, 2)
    assert metricas["area_revoque_ext"] == 92
    assert metricas["longitud_cimientos"] == 60
    assert metricas["area_cubierta"] == 112
    assert metricas["puntos_electricos"] == 29
    assert metricas["puntos_sanitarios"] == 6
    assert metricas["area_entrepisos"] == 0


def test_dos_plantas_duplican_muros_y_agregan_entrepiso():
    una = calcular_metricas(medir()[0])
    dos = calcular_metricas(medir(plantas=2)[0])
    assert dos["area_construida"] == 200 and dos["area_entrepisos"] == 100
    assert dos["area_cubierta"] == una["area_cubierta"]
    assert dos["area_revoque_ext"] == 40 * 2.5 * 2 - 8


def test_las_metricas_cubren_todas_las_que_usan_las_partidas():
    assert set(calcular_metricas(medir()[0])) == set(metrado.METRICAS)


def test_parametros_cambian_las_metricas():
    metricas = calcular_metricas(medir()[0], {"m2_por_punto_electrico": 10, "factor_cubierta": 1.3})
    assert metricas["puntos_electricos"] == 10 and metricas["area_cubierta"] == 130
