import hashlib
import json
import logging
import os
import time
from pathlib import Path

from cs50 import SQL
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from google import genai
from google.genai import errors, types
from werkzeug.exceptions import RequestEntityTooLarge

import catalogo
import metrado
import tipo_cambio
from presupuesto import RespuestaIAInvalida, calcular_presupuesto

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

MODELO = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
# Cambiarla obliga a volver a analizar las imágenes ya guardadas.
VERSION_PROMPT = "medidas-v1"
SEMILLA_IA = 7
FORMATOS_PERMITIDOS = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
TAMANO_MAXIMO_MB = 10
INTENTOS_IA = 3
ESPERA_REINTENTO_S = 2

_numero = {"type": "NUMBER"}
_entero = {"type": "INTEGER"}
ESQUEMA_MEDIDAS = {
    "type": "OBJECT",
    "properties": {
        "es_construccion": {"type": "BOOLEAN"},
        "fuente_medidas": {"type": "STRING", "enum": ["cotas", "escala"]},
        "cotas": {"type": "STRING"},
        "largo_m": _numero,
        "ancho_m": _numero,
        "area_planta_m2": _numero,
        "plantas": _entero,
        "altura_muros_m": _numero,
        "perimetro_exterior_m": _numero,
        "muros_interiores_m": _numero,
        "puertas_exteriores": _entero,
        "puertas_interiores": _entero,
        "ventanas": _entero,
        "area_ventanas_m2": _numero,
        "banos": _entero,
        "dormitorios": _entero,
        "cocinas": _entero,
        "tipo_muro": {"type": "STRING", "enum": list(metrado.TIPOS["tipo_muro"])},
        "tipo_cubierta": {"type": "STRING", "enum": list(metrado.TIPOS["tipo_cubierta"])},
    },
    "required": [
        "es_construccion", "fuente_medidas", "cotas", "largo_m", "ancho_m", "area_planta_m2", "plantas",
        "altura_muros_m", "perimetro_exterior_m", "muros_interiores_m", "puertas_exteriores",
        "puertas_interiores", "ventanas", "area_ventanas_m2", "banos", "dormitorios", "cocinas",
        "tipo_muro", "tipo_cubierta",
    ],
    "propertyOrdering": [
        "es_construccion", "fuente_medidas", "cotas", "largo_m", "ancho_m", "area_planta_m2", "plantas",
        "altura_muros_m", "perimetro_exterior_m", "muros_interiores_m", "puertas_exteriores",
        "puertas_interiores", "ventanas", "area_ventanas_m2", "banos", "dormitorios", "cocinas",
        "tipo_muro", "tipo_cubierta",
    ],
}

PROMPT = """
Eres un arquitecto que hace cómputos métricos de viviendas en Santa Cruz de la Sierra, Bolivia.
Tu única tarea es MEDIR lo que muestra la imagen. No calcules materiales, mano de obra, costos ni plazos:
el sistema los calcula con sus propios rendimientos a partir de tus medidas.

CÓMO MEDIR:
1. Si la imagen tiene cotas, úsalas y escribe "fuente_medidas": "cotas". Suma las cotas parciales de cada lado
   para obtener el largo y el ancho totales y anota esas sumas en "cotas" (ejemplo: "largo 3 + 4 + 3.5 + 4 = 14.5; ancho 4 + 4 = 8").
2. Si no hay cotas, estima con la escala de las puertas (0.90 m de ancho y 2.10 m de alto) y escribe "fuente_medidas": "escala".
3. "area_planta_m2": superficie techada de UNA planta, con galerías techadas y sin patios abiertos.
4. "perimetro_exterior_m": longitud total de los muros de fachada de una planta.
   "muros_interiores_m": suma de las longitudes de los muros divisorios de una planta.
5. Cuenta en TODA la vivienda: puertas exteriores, puertas interiores, ventanas, baños, dormitorios y cocinas.
   "area_ventanas_m2": suma de la superficie de todas las ventanas.
6. "altura_muros_m": altura de piso a techo; usa 2.6 si no se ve.
7. "tipo_muro": "ladrillo_6h", salvo que se vea ladrillo macizo visto ("adobito").
   "tipo_cubierta": "teja", "calamina" o "losa" según lo que se vea.
8. Si la imagen no es un plano, una fachada o una construcción, devuelve "es_construccion": false y 0 en las medidas.
Usa números con punto decimal. No inventes ambientes que no se ven.
"""

logging.basicConfig(level=logging.INFO)

FRONTEND_DIR = BASE_DIR / "frontend"

app = Flask(
    __name__,
    template_folder=str(FRONTEND_DIR / "templates"),
    static_folder=str(FRONTEND_DIR / "static"),
)
# Margen de 1 MB para las cabeceras del formulario; el tamaño de la imagen se valida aparte.
app.config["MAX_CONTENT_LENGTH"] = (TAMANO_MAXIMO_MB + 1) * 1024 * 1024

RUTA_DB = Path(os.getenv("ARQUI_DB") or BASE_DIR / "arqui.db")


def preparar_base():
    """Crea arqui.db desde los CSV si falta o si es de una versión anterior (que se respalda)."""
    version = catalogo.version_esquema(RUTA_DB)
    if RUTA_DB.exists() and version == catalogo.VERSION_ESQUEMA:
        return
    if RUTA_DB.exists():
        respaldo = RUTA_DB.with_name(f"{RUTA_DB.stem}.v{version}.bak")
        RUTA_DB.replace(respaldo)
        logging.warning("%s era de una versión anterior; se guardó como %s", RUTA_DB.name, respaldo.name)
    paralelo = historico = None
    try:
        paralelo = tipo_cambio.consultar_apis()["paralelo"]
        historico = tipo_cambio.historico()
    except RuntimeError:
        pass
    catalogo.sincronizar(RUTA_DB, paralelo, historico)


preparar_base()
db = SQL(f"sqlite:///{RUTA_DB.as_posix()}")

_cliente = None


class SinClaveIA(RuntimeError):
    """Falta GEMINI_API_KEY."""


def obtener_cliente():
    global _cliente
    if _cliente is None:
        _cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return _cliente


def error(mensaje, codigo):
    return jsonify({"error": mensaje}), codigo


def consultar_ia(imagen, formato):
    """Pide a Gemini solo las medidas, con la configuración más repetible posible."""
    for intento in range(INTENTOS_IA):
        try:
            respuesta = obtener_cliente().models.generate_content(
                model=MODELO,
                contents=[PROMPT, types.Part.from_bytes(data=imagen, mime_type=formato)],
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    seed=SEMILLA_IA,
                    thinking_config=types.ThinkingConfig(thinking_budget=0),
                    response_mime_type="application/json",
                    response_schema=ESQUEMA_MEDIDAS,
                ),
            )
            return respuesta.text
        except errors.ServerError:
            # Gemini responde 503 cuando está saturado; suele pasar al reintentar.
            if intento == INTENTOS_IA - 1:
                raise
            time.sleep(ESPERA_REINTENTO_S)


def leer_catalogo():
    insumos = db.execute(
        "SELECT id, codigo, categoria, nombre, unidad, precio_unitario, tipo_cambio_ref, sensibilidad_dolar, "
        "fuente, fecha_precio, confianza FROM items_construccion WHERE activo = 1 ORDER BY id"
    )
    filas = db.execute(
        "SELECT p.codigo, p.nombre, p.unidad, p.metrica, p.factor, p.condicion, p.fuente, "
        "i.codigo AS insumo, r.cantidad FROM partidas p "
        "JOIN rendimientos r ON r.partida_id = p.id JOIN items_construccion i ON i.id = r.item_id "
        "WHERE p.activo = 1 AND i.activo = 1 ORDER BY p.codigo, i.id"
    )
    partidas = {}
    for fila in filas:
        if fila["codigo"] not in partidas:
            partidas[fila["codigo"]] = {
                **{clave: fila[clave] for clave in ("codigo", "nombre", "unidad", "metrica", "factor", "condicion", "fuente")},
                "componentes": [],
            }
        partidas[fila["codigo"]]["componentes"].append({"insumo": fila["insumo"], "cantidad": fila["cantidad"]})
    parametros = {fila["clave"]: fila["valor"] for fila in db.execute("SELECT clave, valor FROM parametros")}
    version = db.execute("SELECT valor FROM metadatos WHERE clave = 'version_catalogo'")
    return insumos, list(partidas.values()), parametros, version[0]["valor"] if version else "sin versión"


def obtener_medidas(imagen, formato, parametros):
    """Devuelve (analisis_id, medidas, ajustes, desde_cache). La misma imagen reutiliza su análisis."""
    huella = hashlib.sha256(imagen).hexdigest()
    consulta = "SELECT id, medidas FROM analisis WHERE imagen_sha256 = ? AND modelo = ? AND version_prompt = ?"
    guardado = db.execute(consulta, huella, MODELO, VERSION_PROMPT)
    if guardado:
        datos = json.loads(guardado[0]["medidas"])
        return guardado[0]["id"], datos["medidas"], datos["ajustes"], True
    if not os.getenv("GEMINI_API_KEY"):
        raise SinClaveIA()
    texto = consultar_ia(imagen, formato)
    app.logger.info("Respuesta de la IA: %s", texto)
    medidas, ajustes = metrado.interpretar_respuesta(texto, parametros)
    db.execute(
        "INSERT OR IGNORE INTO analisis (imagen_sha256, modelo, version_prompt, respuesta_ia, medidas) VALUES (?, ?, ?, ?, ?)",
        huella, MODELO, VERSION_PROMPT, texto, json.dumps({"medidas": medidas, "ajustes": ajustes}, ensure_ascii=False),
    )
    # Si otro envío de la misma imagen guardó antes su medición, se usa esa para que el presupuesto coincida.
    guardado = db.execute(consulta, huella, MODELO, VERSION_PROMPT)[0]
    datos = json.loads(guardado["medidas"])
    return guardado["id"], datos["medidas"], datos["ajustes"], False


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

    insumos, partidas, parametros, version = leer_catalogo()
    try:
        analisis_id, medidas, ajustes, desde_cache = obtener_medidas(imagen, archivo.mimetype, parametros)
        metricas = metrado.calcular_metricas(medidas, parametros)
        cotizacion = tipo_cambio.obtener(db)
        resultado = calcular_presupuesto(insumos, partidas, metricas, medidas, cotizacion, parametros)
    except SinClaveIA:
        app.logger.error("Falta la variable GEMINI_API_KEY")
        return error("El servidor no tiene configurada la clave de la IA.", 503)
    except RespuestaIAInvalida as problema:
        app.logger.warning("Respuesta de la IA no utilizable: %s", problema)
        return error(f"{problema}. Prueba con una imagen más clara de la fachada o plano.", 422)
    except Exception:
        app.logger.exception("Falló la consulta a Gemini")
        return error("No se pudo consultar a la IA. Intenta de nuevo en unos minutos.", 502)

    resultado.update(
        medidas=medidas, ajustes=ajustes, metricas=metricas, analisis_id=analisis_id,
        desde_cache=desde_cache, version_catalogo=version, modelo=MODELO,
    )
    resultado["presupuesto_id"] = db.execute(
        "INSERT INTO presupuestos (analisis_id, tipo_cambio, version_catalogo, total, total_usd, costo_m2, resultado) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        analisis_id, cotizacion["paralelo"], version, resultado["total"], resultado["total_usd"],
        resultado["costo_m2"], json.dumps(resultado, ensure_ascii=False),
    )
    return jsonify(resultado)


@app.route("/presupuestos/<int:presupuesto_id>")
def ver_presupuesto(presupuesto_id):
    """Devuelve un presupuesto ya entregado, tal como se calculó."""
    filas = db.execute("SELECT creado_en, resultado FROM presupuestos WHERE id = ?", presupuesto_id)
    if not filas:
        return error("No existe ese presupuesto.", 404)
    return jsonify({**json.loads(filas[0]["resultado"]), "presupuesto_id": presupuesto_id, "creado_en": filas[0]["creado_en"]})


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
