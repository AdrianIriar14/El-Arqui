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
PRECIOS = """codigo,categoria,nombre,unidad,precio_bs,sensibilidad_dolar,fuente,fecha_precio,tipo_cambio
CEMENTO,Material Base,Cemento,Bolsa,80,0.5,Prueba,2026-01-10,10
CERAMICA,Acabado,Cerámica,m2,100,0,Prueba,2026-02-01,10
ALBANIL,Mano de Obra,Albañil,Día,200,0,Prueba,2026-03-01,
CABLE,Instalaciones,Cable,Metro,10,1,Prueba,2026-03-01,10
"""
PARAMETROS = """clave,valor,descripcion
gastos_generales_pct,10,Gastos generales
utilidad_pct,10,Utilidad
impuestos_pct,0,Impuestos
tipo_cambio_respaldo,10,Respaldo
"""


def crear_carpeta_datos(carpeta, precios=PRECIOS, parametros=PARAMETROS):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    shutil.copy(RAIZ / "db" / "schema.sql", carpeta / "schema.sql")
    (carpeta / "precios.csv").write_text(precios, encoding="utf-8")
    (carpeta / "parametros.csv").write_text(parametros, encoding="utf-8")
    return carpeta


def cotizacion_falsa():
    return {"paralelo": PARALELO_PRUEBA, "oficial": 11.0, "fuente": "prueba"}


# Las pruebas no usan internet ni la base de datos real.
tipo_cambio.consultar_apis = cotizacion_falsa
_temporal = Path(tempfile.mkdtemp(prefix="arqui-pruebas-"))
os.environ["ARQUI_DB"] = str(_temporal / "arqui.db")
catalogo.sincronizar(os.environ["ARQUI_DB"], carpeta=crear_carpeta_datos(_temporal / "db"))
