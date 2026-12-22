"""Cotización del dólar en Bolivia (Bs por USD): consulta APIs públicas y la guarda en SQLite."""
import json
import logging
import os
import urllib.request
from datetime import datetime, timedelta, timezone

HORAS_VIGENCIA = float(os.getenv("TIPO_CAMBIO_HORAS", "6"))
SEGUNDOS_ESPERA = 6
registro = logging.getLogger(__name__)


def _descargar(url):
    peticion = urllib.request.Request(url, headers={"User-Agent": "El-Arqui/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(peticion, timeout=SEGUNDOS_ESPERA) as respuesta:
        return json.load(respuesta)


def _cotizacion(valor):
    """Devuelve el valor como float si parece una cotización real; si no, None."""
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return round(numero, 4) if 1 < numero < 100 else None


def _paralelo_bo():
    paralelo = _cotizacion(_descargar("https://paralelo.bo/api/v1/rate")["median"])
    try:
        oficial = _cotizacion(_descargar("https://bo.dolarapi.com/v1/dolares/oficial")["venta"])
    except Exception:
        oficial = None
    return {"paralelo": paralelo, "oficial": oficial, "fuente": "paralelo.bo"}


def _dolares_a_bolivianos():
    datos = _descargar("https://api.dolaresabolivianos.com/api/v1/data/last?timezone=UTC")[0]
    compra, venta = _cotizacion(datos["best_buy_price"]), _cotizacion(datos["best_sell_price"])
    paralelo = round((compra + venta) / 2, 4) if compra and venta else None
    return {"paralelo": paralelo, "oficial": _cotizacion(datos.get("bcb_buy")), "fuente": "dolaresabolivianos.com"}


def consultar_apis():
    """Consulta la cotización en internet. Lanza RuntimeError si ninguna fuente responde."""
    for fuente in (_paralelo_bo, _dolares_a_bolivianos):
        try:
            cotizacion = fuente()
        except Exception as problema:
            registro.warning("No respondió %s: %s", fuente.__name__, problema)
            continue
        if cotizacion["paralelo"]:
            return cotizacion
    raise RuntimeError("Ninguna fuente de tipo de cambio respondió")


def historico():
    """Serie diaria del paralelo como {"AAAA-MM-DD": Bs por USD}. Lanza RuntimeError si falla."""
    try:
        puntos = _descargar("https://paralelo.bo/api/v1/historical.json")["points"]
        serie = {punto["t"][:10]: _cotizacion(punto["v"]) for punto in puntos}
    except Exception as problema:
        raise RuntimeError("No se pudo consultar el histórico del dólar") from problema
    return {fecha: valor for fecha, valor in serie.items() if valor}


def _ahora():
    return datetime.now(timezone.utc)


def _respuesta(fila, desactualizado):
    return {
        "paralelo": float(fila["paralelo"]),
        "oficial": float(fila["oficial"]) if fila["oficial"] is not None else None,
        "fuente": fila["fuente"],
        "consultado_en": fila["consultado_en"],
        "desactualizado": desactualizado,
    }


def obtener(db):
    """Devuelve la cotización vigente; consulta internet solo si la guardada ya venció.

    db: objeto con execute(sql, *args) que devuelve filas como diccionarios (cs50.SQL).
    """
    filas = db.execute("SELECT * FROM tipos_cambio ORDER BY id DESC LIMIT 1")
    ultimo = filas[0] if filas else None
    if ultimo:
        edad = _ahora() - datetime.fromisoformat(ultimo["consultado_en"])
        if edad < timedelta(hours=HORAS_VIGENCIA):
            return _respuesta(ultimo, desactualizado=False)

    try:
        nuevo = consultar_apis()
    except Exception as problema:
        registro.warning("Se usa la última cotización guardada: %s", problema)
        if ultimo:
            return _respuesta(ultimo, desactualizado=True)
        respaldo = db.execute("SELECT valor FROM parametros WHERE clave = 'tipo_cambio_respaldo'")[0]["valor"]
        return _respuesta(
            {"paralelo": respaldo, "oficial": None, "fuente": "valor de respaldo", "consultado_en": None},
            desactualizado=True,
        )

    nuevo["consultado_en"] = _ahora().isoformat(timespec="seconds")
    db.execute(
        "INSERT INTO tipos_cambio (consultado_en, oficial, paralelo, fuente) VALUES (?, ?, ?, ?)",
        nuevo["consultado_en"], nuevo["oficial"], nuevo["paralelo"], nuevo["fuente"],
    )
    return _respuesta(nuevo, desactualizado=False)
