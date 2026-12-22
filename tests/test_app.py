import io
import json
import sqlite3

import pytest

import app as modulo
from conftest import MEDIDAS


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    modulo.db.execute("DELETE FROM presupuestos")
    modulo.db.execute("DELETE FROM analisis")
    return modulo.app.test_client()


def simular_ia(monkeypatch, texto=json.dumps(MEDIDAS), falla=None):
    llamadas = []

    def consultar(imagen, formato):
        llamadas.append(formato)
        if falla:
            raise falla
        return texto

    monkeypatch.setattr(modulo, "consultar_ia", consultar)
    return llamadas


def enviar(cliente, contenido=b"imagen", nombre="plano.png", formato="image/png"):
    return cliente.post(
        "/analizar",
        data={"file": (io.BytesIO(contenido), nombre, formato)},
        content_type="multipart/form-data",
    )


def test_pagina_principal(cliente):
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert "El Arqui" in respuesta.get_data(as_text=True)


def test_calcula_el_presupuesto_desde_las_medidas(cliente, monkeypatch):
    llamadas = simular_ia(monkeypatch)
    respuesta = enviar(cliente)
    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    # Muro de 138.64 m² y piso de 100 m²; el cemento (sensibilidad 0.5) sube 10 % y el cable 20 % con el dólar a 12.
    assert [partida["codigo"] for partida in datos["partidas"]] == ["ELECTRICA", "MURO", "PISO"]
    cantidades = {item["codigo"]: item["cantidad"] for item in datos["detalle"]}
    assert cantidades == {"CEMENTO": 69.32, "CERAMICA": 100, "ALBANIL": 18.86, "CABLE": 100, "MEZCLADORA": 1.39}
    assert (datos["materiales"], datos["acabados"], datos["mano_obra"], datos["instalaciones"], datos["equipo"]) == (
        6100.16, 10000, 3772, 1200, 139)
    assert datos["costo_directo"] == 21211.16
    assert datos["total"] == 25665.51
    assert datos["tiempo"] == 2
    assert datos["medidas"]["area_planta_m2"] == 100 and datos["ajustes"] == []
    assert datos["desde_cache"] is False and datos["version_catalogo"]
    assert llamadas == ["image/png"]


def test_la_misma_imagen_reutiliza_su_analisis(cliente, monkeypatch):
    llamadas = simular_ia(monkeypatch)
    primero = enviar(cliente).get_json()
    segundo = enviar(cliente).get_json()
    assert len(llamadas) == 1 and segundo["desde_cache"] is True
    assert segundo["total"] == primero["total"] and segundo["analisis_id"] == primero["analisis_id"]
    enviar(cliente, contenido=b"otra imagen")
    assert len(llamadas) == 2


def test_imagen_ya_analizada_no_necesita_la_clave(cliente, monkeypatch):
    simular_ia(monkeypatch)
    enviar(cliente)
    monkeypatch.delenv("GEMINI_API_KEY")
    assert enviar(cliente).status_code == 200


def test_cada_presupuesto_queda_guardado(cliente, monkeypatch):
    simular_ia(monkeypatch)
    datos = enviar(cliente).get_json()
    guardado = cliente.get(f"/presupuestos/{datos['presupuesto_id']}").get_json()
    assert guardado["total"] == datos["total"] and guardado["creado_en"]
    assert cliente.get("/presupuestos/999999").status_code == 404


def test_el_prompt_solo_pide_medidas():
    assert "MEDIR" in modulo.PROMPT
    assert "precio" not in modulo.PROMPT.lower()
    assert "items" not in modulo.ESQUEMA_MEDIDAS["properties"]


def test_la_ia_se_consulta_con_configuracion_repetible(monkeypatch):
    configuraciones = []

    class Modelos:
        def generate_content(self, **argumentos):
            configuraciones.append(argumentos["config"])
            return type("Respuesta", (), {"text": "{}"})()

    monkeypatch.setattr(modulo, "obtener_cliente", lambda: type("Cliente", (), {"models": Modelos()})())
    modulo.consultar_ia(b"imagen", "image/png")
    config = configuraciones[0]
    assert config.temperature == 0 and config.seed == modulo.SEMILLA_IA
    assert config.thinking_config.thinking_budget == 0
    assert config.response_schema == modulo.ESQUEMA_MEDIDAS


def test_imagen_que_no_es_una_obra_no_se_guarda(cliente, monkeypatch):
    llamadas = simular_ia(monkeypatch, json.dumps({**MEDIDAS, "es_construccion": False}))
    assert enviar(cliente).status_code == 422
    assert enviar(cliente).status_code == 422
    assert len(llamadas) == 2


def test_usa_la_ultima_cotizacion_si_no_hay_internet(cliente, monkeypatch):
    simular_ia(monkeypatch)
    assert enviar(cliente).get_json()["tipo_cambio"]["desactualizado"] is False

    def sin_internet():
        raise RuntimeError("sin conexión")

    monkeypatch.setattr(modulo.tipo_cambio, "consultar_apis", sin_internet)
    monkeypatch.setattr(modulo.tipo_cambio, "HORAS_VIGENCIA", 0)
    datos = enviar(cliente).get_json()
    assert datos["tipo_cambio"]["desactualizado"] is True
    assert datos["instalaciones"] == 1200


def test_sin_archivo(cliente):
    assert cliente.post("/analizar").status_code == 400


def test_archivo_vacio(cliente, monkeypatch):
    simular_ia(monkeypatch)
    assert enviar(cliente, contenido=b"").status_code == 400


def test_formato_no_soportado(cliente, monkeypatch):
    llamadas = simular_ia(monkeypatch)
    assert enviar(cliente, nombre="plano.pdf", formato="application/pdf").status_code == 415
    assert llamadas == []


def test_imagen_demasiado_grande(cliente, monkeypatch):
    simular_ia(monkeypatch)
    limite = modulo.TAMANO_MAXIMO_MB * 1024 * 1024
    assert enviar(cliente, contenido=b"x" * (limite + 1)).status_code == 413
    assert enviar(cliente, contenido=b"x" * (limite * 2)).status_code == 413


def test_imagen_en_el_limite_se_acepta(cliente, monkeypatch):
    simular_ia(monkeypatch)
    limite = modulo.TAMANO_MAXIMO_MB * 1024 * 1024
    assert enviar(cliente, contenido=b"x" * limite).status_code == 200


def test_sin_clave_configurada(cliente, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    assert enviar(cliente).status_code == 503


def test_fallo_de_la_ia_no_expone_detalles(cliente, monkeypatch):
    simular_ia(monkeypatch, falla=RuntimeError("API key secreta inválida"))
    respuesta = enviar(cliente)
    assert respuesta.status_code == 502
    assert "secreta" not in respuesta.get_data(as_text=True)


@pytest.mark.parametrize("texto", ["[]", "no es json", '{"area_planta_m2": 3}'])
def test_respuesta_inutilizable_de_la_ia(cliente, monkeypatch, texto):
    simular_ia(monkeypatch, texto)
    respuesta = enviar(cliente)
    assert respuesta.status_code == 422
    assert respuesta.get_json()["error"]


def test_reintenta_si_gemini_esta_saturado(monkeypatch):
    intentos = []

    class Modelos:
        def generate_content(self, **_):
            intentos.append(1)
            if len(intentos) < 3:
                raise modulo.errors.ServerError(503, {"error": {"message": "saturado"}})
            return type("Respuesta", (), {"text": "listo"})()

    monkeypatch.setattr(modulo, "obtener_cliente", lambda: type("Cliente", (), {"models": Modelos()})())
    monkeypatch.setattr(modulo, "ESPERA_REINTENTO_S", 0)
    assert modulo.consultar_ia(b"imagen", "image/png") == "listo"
    assert len(intentos) == 3


def test_base_de_una_version_anterior_se_respalda_y_se_recrea(tmp_path, monkeypatch):
    vieja = tmp_path / "arqui.db"
    conexion = sqlite3.connect(vieja)
    conexion.execute("CREATE TABLE items_construccion (id INTEGER)")
    conexion.commit()
    conexion.close()
    monkeypatch.setattr(modulo, "RUTA_DB", vieja)
    modulo.preparar_base()
    assert (tmp_path / "arqui.v0.bak").exists()
    assert modulo.catalogo.version_esquema(vieja) == modulo.catalogo.VERSION_ESQUEMA
