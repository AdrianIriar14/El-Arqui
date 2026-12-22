import io
import json

import pytest

import app as modulo


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba")
    return modulo.app.test_client()


def simular_ia(monkeypatch, texto=None, falla=None):
    llamadas = []

    def consultar(prompt, imagen, formato):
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


def test_analiza_con_precios_de_la_base_de_datos(cliente, monkeypatch):
    llamadas = simular_ia(monkeypatch, json.dumps({
        "area_m2": 90,
        "items": [
            {"id": 1, "cantidad": 100}, {"id": 2, "cantidad": 90},
            {"id": 3, "cantidad": 30}, {"id": 4, "cantidad": 50},
        ],
    }))
    respuesta = enviar(cliente)
    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    # Dólar de 10 a 12: el cemento (sensibilidad 0.5) sube 10 % y el cable (1) sube 20 %.
    assert (datos["materiales"], datos["acabados"], datos["mano_obra"], datos["instalaciones"]) == (8800, 9000, 6000, 600)
    assert datos["costo_directo"] == 24400
    assert datos["total"] == 29524
    assert datos["total_usd"] == 2460.33
    assert datos["tipo_cambio"]["paralelo"] == 12
    assert datos["tiempo"] == 6
    assert llamadas == ["image/png"]


def test_el_prompt_no_incluye_precios(cliente, monkeypatch):
    prompts = []
    monkeypatch.setattr(modulo, "consultar_ia", lambda prompt, *_: prompts.append(prompt) or "{}")
    enviar(cliente)
    assert "Cemento" in prompts[0] and "precio" not in prompts[0]


def test_usa_la_ultima_cotizacion_si_no_hay_internet(cliente, monkeypatch):
    simular_ia(monkeypatch, json.dumps({"area_m2": 30, "items": [{"id": 4, "cantidad": 10}]}))
    assert enviar(cliente).get_json()["tipo_cambio"]["desactualizado"] is False

    def sin_internet():
        raise RuntimeError("sin conexión")

    monkeypatch.setattr(modulo.tipo_cambio, "consultar_apis", sin_internet)
    monkeypatch.setattr(modulo.tipo_cambio, "HORAS_VIGENCIA", 0)
    datos = enviar(cliente).get_json()
    assert datos["tipo_cambio"]["desactualizado"] is True
    assert datos["instalaciones"] == 120


def test_sin_archivo(cliente):
    assert cliente.post("/analizar").status_code == 400


def test_archivo_vacio(cliente, monkeypatch):
    simular_ia(monkeypatch, "{}")
    assert enviar(cliente, contenido=b"").status_code == 400


def test_formato_no_soportado(cliente, monkeypatch):
    llamadas = simular_ia(monkeypatch, "{}")
    assert enviar(cliente, nombre="plano.pdf", formato="application/pdf").status_code == 415
    assert llamadas == []


def test_imagen_demasiado_grande(cliente, monkeypatch):
    simular_ia(monkeypatch, "{}")
    limite = modulo.TAMANO_MAXIMO_MB * 1024 * 1024
    assert enviar(cliente, contenido=b"x" * (limite + 1)).status_code == 413
    assert enviar(cliente, contenido=b"x" * (limite * 2)).status_code == 413


def test_imagen_en_el_limite_se_acepta(cliente, monkeypatch):
    simular_ia(monkeypatch, json.dumps({"area_m2": 30, "items": [{"id": 1, "cantidad": 1}]}))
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


@pytest.mark.parametrize("texto", ["[]", "no es json", '{"area_m2": 80, "items": []}'])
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
    assert modulo.consultar_ia("prompt", b"imagen", "image/png") == "listo"
    assert len(intentos) == 3
