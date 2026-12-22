import sqlite3

import pytest

import catalogo
from conftest import PARTIDAS, PRECIOS, RENDIMIENTOS, crear_carpeta_datos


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
    assert resumen == {"nuevos": 6, "actualizados": 0, "desactivados": 0, "total": 6, "partidas": 4, "cotizaciones": 0}
    assert consultar(ruta, "SELECT COUNT(*) FROM historial_precios") == [(6,)]
    assert consultar(ruta, "SELECT COUNT(*) FROM rendimientos") == [(7,)]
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
    assert resumen == {"nuevos": 0, "actualizados": 0, "desactivados": 0, "total": 6, "partidas": 4, "cotizaciones": 0}
    assert consultar(ruta, "SELECT COUNT(*) FROM historial_precios") == [(6,)]
    assert consultar(ruta, "SELECT COUNT(*) FROM rendimientos") == [(7,)]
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
    sin_vidrio = "\n".join(linea for linea in PRECIOS.splitlines() if not linea.startswith("VIDRIO")) + "\n"
    (carpeta / "precios.csv").write_text(sin_vidrio, encoding="utf-8")
    assert catalogo.sincronizar(ruta, 12, carpeta=carpeta)["desactivados"] == 1
    assert consultar(ruta, "SELECT activo FROM items_construccion WHERE codigo = 'VIDRIO'") == [(0,)]
    (carpeta / "precios.csv").write_text(PRECIOS, encoding="utf-8")
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    assert consultar(ruta, "SELECT id, activo FROM items_construccion WHERE codigo = 'VIDRIO'") == [(6, 1)]


@pytest.mark.parametrize("original, roto", [
    ("Cemento,Bolsa,80,", "Cemento,Bolsa,ochenta,"),
    ("Cemento,Bolsa,80,", "Cemento,Bolsa,-5,"),
    ("Cemento,Bolsa,80,0.5", "Cemento,Bolsa,80,1.5"),
    ("2026-01-10", "10/01/2026"),
    ("Material Base", "Materiales"),
    ("CERAMICA,", "CEMENTO,"),
    ("Prueba,2026-01-10,10,alta", "Prueba,2026-01-10,10,segura"),
    ("Cemento,Bolsa,", "Cemento,Saco,"),
    ("CABLE,", "CABLE-2,"),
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
    assert resumen["nuevos"] == resumen["total"] > 30
    assert resumen["partidas"] > 20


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


def test_cotizaciones_usan_la_mediana_de_la_ultima_de_cada_proveedor(datos):
    ruta, carpeta = datos
    (carpeta / "cotizaciones.csv").write_text(
        "insumo,proveedor,precio_bs,fecha,referencia\n"
        "CEMENTO,Ferretería A,70,2026-01-01,\n"
        "CEMENTO,Ferretería A,90,2026-04-01,\n"
        "CEMENTO,Ferretería B,84,2026-04-02,\n"
        "CEMENTO,Ferretería C,86,2026-03-15,https://ejemplo.bo\n",
        encoding="utf-8",
    )
    assert catalogo.sincronizar(ruta, 12, carpeta=carpeta)["cotizaciones"] == 4
    fila = "SELECT precio_unitario, fecha_precio, confianza, fuente FROM items_construccion WHERE codigo = 'CEMENTO'"
    precio, fecha, confianza, fuente = consultar(ruta, fila)[0]
    assert (precio, fecha, confianza) == (86, "2026-04-02", "alta")
    assert fuente.startswith("Mediana de 3")
    assert consultar(ruta, "SELECT COUNT(*) FROM cotizaciones") == [(4,)]


def test_cotizacion_de_un_insumo_que_no_existe(datos):
    ruta, carpeta = datos
    (carpeta / "cotizaciones.csv").write_text(
        "insumo,proveedor,precio_bs,fecha,referencia\nARENA,Ferretería A,70,2026-01-01,\n", encoding="utf-8")
    with pytest.raises(catalogo.CatalogoInvalido):
        catalogo.sincronizar(ruta, 12, carpeta=carpeta)


@pytest.mark.parametrize("archivo, original, roto", [
    ("partidas.csv", "area_muros,1,tipo_muro=ladrillo_6h", "area_jardin,1,tipo_muro=ladrillo_6h"),
    ("partidas.csv", "tipo_muro=adobito", "tipo_muro=piedra"),
    ("partidas.csv", "PISO,Piso cerámico,m2,area_construida,1", "PISO,Piso cerámico,m2,area_construida,0"),
    ("rendimientos.csv", "PISO,CERAMICA,1", "PISO,MARMOL,1"),
    ("rendimientos.csv", "PISO,CERAMICA,1", "JARDIN,CERAMICA,1"),
    ("rendimientos.csv", "ELECTRICA,CABLE,10", "PISO,CERAMICA,2"),
    ("rendimientos.csv", "ELECTRICA,CABLE,10", "ELECTRICA,CABLE,-1"),
])
def test_partidas_invalidas_no_cambian_la_base(datos, archivo, original, roto):
    ruta, carpeta = datos
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    contenido = {"partidas.csv": PARTIDAS, "rendimientos.csv": RENDIMIENTOS}[archivo]
    (carpeta / archivo).write_text(contenido.replace(original, roto, 1), encoding="utf-8")
    with pytest.raises(catalogo.CatalogoInvalido):
        catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    assert consultar(ruta, "SELECT COUNT(*) FROM rendimientos") == [(7,)]


def test_no_se_puede_quitar_un_insumo_que_usa_una_partida(datos):
    ruta, carpeta = datos
    sin_cable = "\n".join(linea for linea in PRECIOS.splitlines() if not linea.startswith("CABLE")) + "\n"
    (carpeta / "precios.csv").write_text(sin_cable, encoding="utf-8")
    with pytest.raises(catalogo.CatalogoInvalido):
        catalogo.sincronizar(ruta, 12, carpeta=carpeta)


def test_partida_quitada_se_desactiva(datos):
    ruta, carpeta = datos
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    (carpeta / "partidas.csv").write_text(PARTIDAS.replace("MURO-ADOBITO,", "MURO-ADOBITO-X,"), encoding="utf-8")
    (carpeta / "rendimientos.csv").write_text(RENDIMIENTOS.replace("MURO-ADOBITO,", "MURO-ADOBITO-X,"), encoding="utf-8")
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    assert consultar(ruta, "SELECT activo FROM partidas WHERE codigo = 'MURO-ADOBITO'") == [(0,)]
    assert consultar(ruta, "SELECT COUNT(*) FROM partidas WHERE activo = 1") == [(4,)]


def test_la_version_del_catalogo_cambia_con_los_csv(datos):
    ruta, carpeta = datos
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    antes = consultar(ruta, "SELECT valor FROM metadatos WHERE clave = 'version_catalogo'")
    (carpeta / "rendimientos.csv").write_text(RENDIMIENTOS.replace("PISO,CERAMICA,1", "PISO,CERAMICA,1.05"), encoding="utf-8")
    catalogo.sincronizar(ruta, 12, carpeta=carpeta)
    assert consultar(ruta, "SELECT valor FROM metadatos WHERE clave = 'version_catalogo'") != antes


def test_base_de_otra_version_se_rechaza(datos):
    ruta, carpeta = datos
    conexion = sqlite3.connect(ruta)
    conexion.execute("CREATE TABLE items_construccion (id INTEGER)")
    conexion.commit()
    conexion.close()
    with pytest.raises(catalogo.CatalogoInvalido):
        catalogo.sincronizar(ruta, 12, carpeta=carpeta)
