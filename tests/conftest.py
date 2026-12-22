import os
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import catalogo  # noqa: E402
import tipo_cambio  # noqa: E402

PARALELO_PRUEBA = 12.0
PRECIOS = """codigo,categoria,nombre,unidad,precio_bs,sensibilidad_dolar,fuente,fecha_precio,tipo_cambio,confianza
CEMENTO,Material Base,Cemento,Bolsa,80,0.5,Prueba,2026-01-10,10,alta
CERAMICA,Acabado,Cerámica,m2,100,0,Prueba,2026-02-01,10,media
ALBANIL,Mano de Obra,Albañil,Día,200,0,Prueba,2026-03-01,,baja
CABLE,Instalaciones,Cable,Metro,10,1,Prueba,2026-03-01,10,alta
MEZCLADORA,Equipo,Mezcladora,Día,100,0,Prueba,2026-03-01,10,media
VIDRIO,Acabado,Vidrio,m2,50,0,Prueba,2026-03-01,10,baja
"""
PARTIDAS = """codigo,nombre,unidad,metrica,factor,condicion,fuente
MURO,Muro de ladrillo,m2,area_muros,1,tipo_muro=ladrillo_6h,Prueba
MURO-ADOBITO,Muro de adobito,m2,area_muros,1,tipo_muro=adobito,Prueba
PISO,Piso cerámico,m2,area_construida,1,,Prueba
ELECTRICA,Instalación eléctrica,punto,puntos_electricos,1,,Prueba
"""
RENDIMIENTOS = """partida,insumo,cantidad
MURO,CEMENTO,0.5
MURO,ALBANIL,0.1
MURO,MEZCLADORA,0.01
MURO-ADOBITO,CEMENTO,1
PISO,CERAMICA,1
PISO,ALBANIL,0.05
ELECTRICA,CABLE,10
"""
PARAMETROS = """clave,valor,descripcion
gastos_generales_pct,10,Gastos generales
utilidad_pct,10,Utilidad
impuestos_pct,0,Impuestos
tipo_cambio_respaldo,10,Respaldo
m2_por_punto_electrico,10,Superficie por punto
cuadrilla_trabajadores,2,Trabajadores
dias_por_semana,5,Días por semana
"""
# Vivienda de 10 x 10 m con métricas fáciles de verificar a mano.
MEDIDAS = {
    "es_construccion": True, "fuente_medidas": "cotas", "cotas": "largo 10; ancho 10",
    "largo_m": 10, "ancho_m": 10, "area_planta_m2": 100, "plantas": 1, "altura_muros_m": 2.5,
    "perimetro_exterior_m": 40, "muros_interiores_m": 20, "puertas_exteriores": 1,
    "puertas_interiores": 2, "ventanas": 4, "area_ventanas_m2": 6.11, "banos": 1,
    "dormitorios": 2, "cocinas": 1, "tipo_muro": "ladrillo_6h", "tipo_cubierta": "teja",
}


def crear_carpeta_datos(carpeta, precios=PRECIOS, parametros=PARAMETROS, partidas=PARTIDAS, rendimientos=RENDIMIENTOS):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    shutil.copy(RAIZ / "db" / "schema.sql", carpeta / "schema.sql")
    for nombre, contenido in (
        ("precios.csv", precios), ("parametros.csv", parametros),
        ("partidas.csv", partidas), ("rendimientos.csv", rendimientos),
    ):
        (carpeta / nombre).write_text(contenido, encoding="utf-8")
    return carpeta


def cotizacion_falsa():
    return {"paralelo": PARALELO_PRUEBA, "oficial": 11.0, "fuente": "prueba"}


def sin_historico():
    raise RuntimeError("sin internet en las pruebas")


# Las pruebas no usan internet ni la base de datos real.
tipo_cambio.consultar_apis = cotizacion_falsa
tipo_cambio.historico = sin_historico
_temporal = Path(tempfile.mkdtemp(prefix="arqui-pruebas-"))
os.environ["ARQUI_DB"] = str(_temporal / "arqui.db")
catalogo.sincronizar(os.environ["ARQUI_DB"], carpeta=crear_carpeta_datos(_temporal / "db"))
