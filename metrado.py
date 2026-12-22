"""Valida las medidas que lee la IA y calcula las métricas de la vivienda (sin Flask ni IA)."""
import json
import math

TIPOS = {
    "tipo_muro": ("ladrillo_6h", "adobito"),
    "tipo_cubierta": ("teja", "calamina", "losa"),
}
# Cantidades de la vivienda que usan las partidas (columna 'metrica' de db/partidas.csv).
METRICAS = (
    "area_planta", "area_construida", "area_entrepisos", "longitud_cimientos", "area_muros",
    "area_revoque_ext", "area_revoque_int", "area_cubierta", "area_ventanas", "puertas_exteriores",
    "puertas_interiores", "puntos_sanitarios", "puntos_electricos", "banos", "cocinas", "viviendas",
)
# Se usan si falta el valor en db/parametros.csv.
PARAMETROS_POR_DEFECTO = {
    "altura_muros_m": 2.6,
    "factor_cubierta": 1.12,
    "m2_por_punto_electrico": 3.5,
    "puntos_sanitarios_por_bano": 4,
    "puntos_sanitarios_por_cocina": 2,
}
AREA_MINIMA_M2, AREA_MAXIMA_M2 = 15, 1500
ALTURA_PUERTA_EXT_M2 = 0.9 * 2.1
ALTURA_PUERTA_INT_M2 = 0.8 * 2.1


class RespuestaIAInvalida(ValueError):
    """La IA devolvió algo que no se puede convertir en un presupuesto."""


def _numero(valor):
    """Convierte a float; devuelve None si no es un número finito."""
    if isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


def _parametro(parametros, clave):
    valor = _numero((parametros or {}).get(clave))
    return valor if valor and valor > 0 else PARAMETROS_POR_DEFECTO[clave]


def leer_json(texto):
    texto = (texto or "").strip()
    if texto.startswith("```"):
        texto = texto.strip("`").strip()
        if texto.lower().startswith("json"):
            texto = texto[4:]
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as error:
        raise RespuestaIAInvalida("La IA no devolvió un JSON válido") from error
    if not isinstance(datos, dict):
        raise RespuestaIAInvalida("La respuesta de la IA no tiene el formato esperado")
    return datos


def validar_medidas(datos, parametros=None):
    """Devuelve (medidas, ajustes): medidas dentro de rangos de una vivienda y la lista de correcciones hechas."""
    if datos.get("es_construccion") is False:
        raise RespuestaIAInvalida("La imagen no parece un plano o una fachada")
    ajustes = []

    def entero(clave, minimo, maximo, defecto, nombre):
        valor = _numero(datos.get(clave))
        if valor is None or valor < 0:
            ajustes.append(f"No se leyó {nombre}; se usó {defecto}.")
            return defecto
        valor = int(round(valor))
        if not minimo <= valor <= maximo:
            corregido = min(max(valor, minimo), maximo)
            ajustes.append(f"{nombre.capitalize()} ({valor}) fuera de rango; se usó {corregido}.")
            return corregido
        return valor

    largo = _numero(datos.get("largo_m")) or 0
    ancho = _numero(datos.get("ancho_m")) or 0
    largo, ancho = (round(largo, 2), round(ancho, 2)) if largo > 0 and ancho > 0 else (0, 0)
    rectangulo = largo * ancho
    area = _numero(datos.get("area_planta_m2"))
    if area is None or area <= 0:
        if not rectangulo:
            raise RespuestaIAInvalida("La IA no pudo medir la superficie")
        area = rectangulo
        ajustes.append("La superficie se calculó como largo × ancho.")
    elif rectangulo and area > rectangulo * 1.05:
        ajustes.append(f"La superficie leída ({area:g} m²) superaba largo × ancho; se usó {rectangulo:g} m².")
        area = rectangulo
    area = round(area, 2)
    if not AREA_MINIMA_M2 <= area <= AREA_MAXIMA_M2:
        raise RespuestaIAInvalida(f"La superficie detectada ({area:g} m²) no corresponde a una vivienda")

    plantas = entero("plantas", 1, 4, 1, "el número de plantas")

    altura = _numero(datos.get("altura_muros_m"))
    if altura is None or not 2.2 <= altura <= 4.5:
        altura = _parametro(parametros, "altura_muros_m")
        ajustes.append(f"Altura de muros no legible o fuera de rango; se usó {altura:g} m.")

    # El perímetro no puede ser menor que el de un cuadrado de la misma superficie
    # ni mayor que el de una franja de 3 m de ancho.
    minimo_perimetro = 4 * math.sqrt(area)
    maximo_perimetro = 2 * (area / 3 + 3)
    perimetro = _numero(datos.get("perimetro_exterior_m"))
    if perimetro is None or not minimo_perimetro * 0.95 <= perimetro <= maximo_perimetro:
        estimado = 2 * (largo + ancho) if rectangulo else 4.4 * math.sqrt(area)
        estimado = min(max(estimado, minimo_perimetro), maximo_perimetro)
        if perimetro is None:
            ajustes.append(f"No se leyó el perímetro de muros; se usó {estimado:.1f} m.")
        else:
            ajustes.append(f"El perímetro leído ({perimetro:g} m) no es coherente con la superficie; se usó {estimado:.1f} m.")
        perimetro = estimado

    interiores = _numero(datos.get("muros_interiores_m"))
    if interiores is None or not 0 <= interiores <= area * 0.8:
        estimado = round(area * 0.3, 1)
        ajustes.append(f"Longitud de muros interiores no coherente; se usó {estimado:g} m.")
        interiores = estimado

    banos = entero("banos", 1, 6, 1, "el número de baños")
    dormitorios = entero("dormitorios", 0, 10, 1, "el número de dormitorios")
    cocinas = entero("cocinas", 1, 3, 1, "el número de cocinas")
    puertas_ext = entero("puertas_exteriores", 1, 6, 2, "el número de puertas exteriores")
    maximo_interiores = max(2, int(area * plantas / 6))
    puertas_int = entero("puertas_interiores", 0, maximo_interiores, dormitorios + banos, "el número de puertas interiores")
    ventanas = entero("ventanas", 0, max(2, int(area * plantas / 4)), 4, "el número de ventanas")

    area_ventanas = _numero(datos.get("area_ventanas_m2"))
    maximo_ventanas = area * plantas * 0.35
    if area_ventanas is None or area_ventanas < 0 or (ventanas and area_ventanas == 0) or area_ventanas > maximo_ventanas:
        estimado = round(min(ventanas * 1.5, maximo_ventanas), 2)
        ajustes.append(f"Superficie de ventanas no coherente; se usó {estimado:g} m² (1.5 m² por ventana).")
        area_ventanas = estimado

    medidas = {
        "largo_m": largo,
        "ancho_m": ancho,
        "area_planta_m2": area,
        "plantas": plantas,
        "altura_muros_m": round(altura, 2),
        "perimetro_exterior_m": round(perimetro, 2),
        "muros_interiores_m": round(interiores, 2),
        "puertas_exteriores": puertas_ext,
        "puertas_interiores": puertas_int,
        "ventanas": ventanas,
        "area_ventanas_m2": round(area_ventanas, 2),
        "banos": banos,
        "dormitorios": dormitorios,
        "cocinas": cocinas,
        "fuente_medidas": "cotas" if datos.get("fuente_medidas") == "cotas" else "escala",
        "cotas": str(datos.get("cotas") or "")[:300],
    }
    for campo, opciones in TIPOS.items():
        valor = datos.get(campo)
        if valor not in opciones:
            ajustes.append(f"No se reconoció {campo.replace('_', ' ')}; se usó {opciones[0]}.")
            valor = opciones[0]
        medidas[campo] = valor
    return medidas, ajustes


def interpretar_respuesta(texto, parametros=None):
    """Convierte el texto de la IA en (medidas, ajustes)."""
    return validar_medidas(leer_json(texto), parametros)


def calcular_metricas(medidas, parametros=None):
    """Métricas de la vivienda a partir de las medidas validadas."""
    plantas = medidas["plantas"]
    altura = medidas["altura_muros_m"]
    area = medidas["area_planta_m2"]
    perimetro = medidas["perimetro_exterior_m"]
    interiores = medidas["muros_interiores_m"]
    aberturas_ext = medidas["area_ventanas_m2"] + medidas["puertas_exteriores"] * ALTURA_PUERTA_EXT_M2
    puertas_int = medidas["puertas_interiores"] * ALTURA_PUERTA_INT_M2
    area_construida = area * plantas
    metricas = {
        "area_planta": area,
        "area_construida": area_construida,
        "area_entrepisos": area * (plantas - 1),
        "longitud_cimientos": perimetro + interiores,
        "area_muros": max(0, (perimetro + interiores) * altura * plantas - aberturas_ext - puertas_int),
        "area_revoque_ext": max(0, perimetro * altura * plantas - aberturas_ext),
        # Los muros interiores se revocan por las dos caras.
        "area_revoque_int": max(0, (perimetro + 2 * interiores) * altura * plantas - aberturas_ext - 2 * puertas_int),
        "area_cubierta": area * _parametro(parametros, "factor_cubierta"),
        "area_ventanas": medidas["area_ventanas_m2"],
        "puertas_exteriores": medidas["puertas_exteriores"],
        "puertas_interiores": medidas["puertas_interiores"],
        "puntos_sanitarios": medidas["banos"] * _parametro(parametros, "puntos_sanitarios_por_bano")
        + medidas["cocinas"] * _parametro(parametros, "puntos_sanitarios_por_cocina"),
        "puntos_electricos": math.ceil(area_construida / _parametro(parametros, "m2_por_punto_electrico")),
        "banos": medidas["banos"],
        "cocinas": medidas["cocinas"],
        "viviendas": 1,
    }
    return {clave: round(valor, 2) for clave, valor in metricas.items()}
