import sqlite3

import pytest

import catalogo
from conftest import PRECIOS, crear_carpeta_datos


def consultar(ruta, sql):
    conexion = sqlite3.connect(ruta)
    try:
        return conexion.execute(sql).fetchall()
    finally:
        conexion.close()


@pytest.fixture
def datos(tmp_path):
    return tmp_path / "arqui.db", crear_carpeta_datos(tmp_path / "db")


def test_crea_la_base_desde_los_csv(datos):
    ruta, carpeta = datos
    resumen = catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    assert resumen == {"nuevos": 4, "actualizados": 0, "desactivados": 0, "total": 4}
    assert consultar(ruta, "SELECT COUNT(*) FROM historial_precios") == [(4,)]
    # Sin columna tipo_cambio se usa la cotización indicada.
    assert consultar(ruta, "SELECT tipo_cambio_ref FROM items_construccion WHERE codigo = 'ALBANIL'") == [(12,)]
    assert consultar(ruta, "SELECT tipo_cambio_ref FROM items_construccion WHERE codigo = 'CEMENTO'") == [(10,)]


def test_usa_el_dolar_de_la_fecha_del_precio(datos):
    ruta, carpeta = datos
    historico = {"2026-02-20": 9.5, "2026-02-27": 9.8, "2026-03-02": 11}
    catalogo.sincronizar(ruta, 12, historico, carpeta=carpeta)
    assert consultar(ruta, "SELECT tipo_cambio_ref FROM items_construccion WHERE codigo = 'ALBANIL'") == [(9.8,)]


def test_repetir_la_carga_no_duplica_nada(datos):
    ruta, carpeta = datos
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    resumen = catalogo.sincronizar(ruta, 15, carpeta=carpeta)
    assert resumen == {"nuevos": 0, "actualizados": 0, "desactivados": 0, "total": 4}
    assert consultar(ruta, "SELECT COUNT(*) FROM historial_precios") == [(4,)]
    assert consultar(ruta, "SELECT tipo_cambio_ref FROM items_construccion WHERE codigo = 'ALBANIL'") == [(12,)]


def test_cambio_de_precio_conserva_id_y_guarda_historial(datos):
    ruta, carpeta = datos
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    nuevo = PRECIOS.replace("Albañil,Día,200,0,Prueba,2026-03-01,", "Albañil,Día,250,0,Prueba,2026-06-01,")
    (carpeta / "precios.csv").write_text(nuevo, encoding="utf-8")
    resumen = catalogo.sincronizar(ruta, 14, carpeta=carpeta)
    assert resumen["actualizados"] == 1 and resumen["nuevos"] == 0
    fila = "SELECT id, precio_unitario, tipo_cambio_ref FROM items_construccion WHERE codigo = 'ALBANIL'"
    assert consultar(ruta, fila) == [(3, 250, 14)]
    historial = "SELECT precio_unitario FROM historial_precios WHERE item_id = 3 ORDER BY id"
    assert consultar(ruta, historial) == [(200,), (250,)]


def test_item_quitado_del_csv_se_desactiva_y_puede_volver(datos):
    ruta, carpeta = datos
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    sin_cable = "\n".join(linea for linea in PRECIOS.splitlines() if not linea.startswith("CABLE")) + "\n"
    (carpeta / "precios.csv").write_text(sin_cable, encoding="utf-8")
    assert catalogo.sincronizar(ruta, 12, carpeta=carpeta)["desactivados"] == 1
    assert consultar(ruta, "SELECT activo FROM items_construccion WHERE codigo = 'CABLE'") == [(0,)]
    (carpeta / "precios.csv").write_text(PRECIOS, encoding="utf-8")
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    assert consultar(ruta, "SELECT id, activo FROM items_construccion WHERE codigo = 'CABLE'") == [(4, 1)]


@pytest.mark.parametrize("original, roto", [
    ("Cemento,Bolsa,80,", "Cemento,Bolsa,ochenta,"),
    ("Cemento,Bolsa,80,", "Cemento,Bolsa,-5,"),
    ("Cemento,Bolsa,80,0.5", "Cemento,Bolsa,80,1.5"),
    ("2026-01-10", "10/01/2026"),
    ("Material Base", "Materiales"),
    ("CERAMICA,", "CEMENTO,"),
])
def test_csv_invalido_no_cambia_la_base(datos, original, roto):
    ruta, carpeta = datos
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    (carpeta / "precios.csv").write_text(PRECIOS.replace(original, roto, 1), encoding="utf-8")
    with pytest.raises(catalogo.CatalogoInvalido):
        catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    assert consultar(ruta, "SELECT precio_unitario FROM items_construccion WHERE codigo = 'CEMENTO'") == [(80,)]


def test_el_catalogo_real_es_valido(tmp_path):
    resumen = catalogo.sincronizar(tmp_path / "real.db")
    assert resumen["nuevos"] == resumen["total"] > 20


def test_parametros_invalidos_no_dejan_una_base_a_medias(datos):
    ruta, carpeta = datos
    archivo = carpeta / "parametros.csv"
    original = archivo.read_text(encoding="utf-8")
    archivo.write_text(original.replace("impuestos_pct,0,", "impuestos_pct,3,09,"), encoding="utf-8")
    with pytest.raises(catalogo.CatalogoInvalido):
        catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    assert not ruta.exists()


def test_quitar_la_cotizacion_del_csv_vuelve_a_la_del_historico(datos):
    ruta, carpeta = datos
    historico = {"2026-01-05": 9.6}
    catalogo.sincronizar(ruta, 12, historico, carpeta=carpeta)
    archivo = carpeta / "precios.csv"
    archivo.write_text(PRECIOS.replace("Prueba,2026-01-10,10", "Prueba,2026-01-10,"), encoding="utf-8")
    assert catalogo.sincronizar(ruta, 12, historico, carpeta=carpeta)["actualizados"] == 1
    assert consultar(ruta, "SELECT tipo_cambio_ref FROM items_construccion WHERE codigo = 'CEMENTO'") == [(9.6,)]
    assert catalogo.sincronizar(ruta, 12, historico, carpeta=carpeta)["actualizados"] == 0
