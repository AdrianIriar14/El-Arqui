import json
import logging
import os
from pathlib import Path

from cs50 import SQL
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from google import genai
from google.genai import types
from werkzeug.exceptions import RequestEntityTooLarge

from presupuesto import (
    M2_POR_SEMANA,
    RespuestaIAInvalida,
    calcular_presupuesto,
    interpretar_respuesta,
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

MODELO = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
FORMATOS_PERMITIDOS = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
TAMANO_MAXIMO_MB = 10

ESQUEMA_RESPUESTA = {
    "type": "OBJECT",
    "properties": {
        "area_m2": {"type": "NUMBER"},
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "INTEGER"},
                    "cantidad": {"type": "NUMBER"},
                },
                "required": ["id", "cantidad"],
            },
        },
    },
    "required": ["area_m2", "items"],
}

logging.basicConfig(level=logging.INFO)

FRONTEND_DIR = BASE_DIR / "frontend"

app = Flask(
    __name__,
    template_folder=str(FRONTEND_DIR / "templates"),
    static_folder=str(FRONTEND_DIR / "static"),
)
# Margen de 1 MB para las cabeceras del formulario; el tamaño de la imagen se valida aparte.
app.config["MAX_CONTENT_LENGTH"] = (TAMANO_MAXIMO_MB + 1) * 1024 * 1024
db = SQL(f"sqlite:///{(BASE_DIR / 'arqui.db').as_posix()}")

_cliente = None


def obtener_cliente():
    global _cliente
    if _cliente is None:
        _cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return _cliente


def error(mensaje, codigo):
    return jsonify({"error": mensaje}), codigo


def construir_prompt(catalogo):
    catalogo_ia = [
        {"id": item["id"], "nombre": item["nombre"], "unidad": item["unidad"]}
        for item in catalogo
    ]
    return f"""
Actúa como un Arquitecto e Ingeniero Civil experto que trabaja en Santa Cruz de la Sierra, Bolivia.
Analiza esta imagen de una fachada o plano y estima las cantidades necesarias para su construcción.
Toma en cuenta el contexto cruceño: clima cálido, lluvias, métodos constructivos locales y el uso frecuente de ladrillo y hormigón armado.

REGLAS:
1. Estima los metros cuadrados (m2) totales de construcción y devuélvelos en "area_m2".
2. Calcula cantidades realistas para cada ítem del catálogo basándote en esos m2, respetando la unidad de cada ítem.
3. Para la mano de obra considera que la obra dura 1 semana por cada {M2_POR_SEMANA} m2.
4. Usa únicamente los "id" del catálogo e incluye solo los ítems con cantidad mayor a 0.
5. Si la imagen no es una fachada, un plano o una construcción, devuelve "area_m2": 0 y "items": [].

CATÁLOGO DISPONIBLE:
{json.dumps(catalogo_ia, ensure_ascii=False, indent=2)}
"""


def consultar_ia(prompt, imagen, formato):
    respuesta = obtener_cliente().models.generate_content(
        model=MODELO,
        contents=[prompt, types.Part.from_bytes(data=imagen, mime_type=formato)],
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=ESQUEMA_RESPUESTA,
        ),
    )
    return respuesta.text


@app.errorhandler(RequestEntityTooLarge)
def imagen_muy_grande(_=None):
    return error(f"La imagen supera el máximo de {TAMANO_MAXIMO_MB} MB.", 413)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analizar", methods=["POST"])
def analizar_presupuesto():
    archivo = request.files.get("file")
    if archivo is None or not archivo.filename:
        return error("No se envió ninguna imagen.", 400)
    if archivo.mimetype not in FORMATOS_PERMITIDOS:
        return error("Formato no soportado. Usa una imagen JPG, PNG o WEBP.", 415)

    imagen = archivo.read()
    if not imagen:
        return error("La imagen está vacía.", 400)
    if len(imagen) > TAMANO_MAXIMO_MB * 1024 * 1024:
        return imagen_muy_grande()

    if not os.getenv("GEMINI_API_KEY"):
        app.logger.error("Falta la variable GEMINI_API_KEY")
        return error("El servidor no tiene configurada la clave de la IA.", 503)

    catalogo = db.execute(
        "SELECT id, categoria, nombre, unidad, precio_unitario FROM items_construccion"
    )

    try:
        texto = consultar_ia(construir_prompt(catalogo), imagen, archivo.mimetype)
    except Exception:
        app.logger.exception("Falló la consulta a Gemini")
        return error("No se pudo consultar a la IA. Intenta de nuevo en unos minutos.", 502)

    app.logger.info("Respuesta de la IA: %s", texto)

    try:
        area_m2, cantidades = interpretar_respuesta(texto)
        return jsonify(calcular_presupuesto(catalogo, area_m2, cantidades))
    except RespuestaIAInvalida as problema:
        app.logger.warning("Respuesta de la IA no utilizable: %s", problema)
        return error(f"{problema}. Prueba con una imagen más clara de la fachada o plano.", 422)


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
