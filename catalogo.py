"""Carga los CSV de db/ (precios, cotizaciones, partidas, rendimientos y parámetros) en SQLite."""
import csv
import hashlib
import sqlite3
import statistics
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

import metrado

BASE_DIR = Path(__file__).resolve().parent
CARPETA_DB = BASE_DIR / "db"
# Debe coincidir con el PRAGMA user_version de db/schema.sql.
VERSION_ESQUEMA = 3
COLUMNAS_PRECIOS = [
    "codigo", "categoria", "nombre", "unidad", "precio_bs",
    "sensibilidad_dolar", "fuente", "fecha_precio", "tipo_cambio", "confianza",
]
COLUMNAS_COTIZACIONES = ["insumo", "proveedor", "precio_bs", "fecha", "referencia"]
COLUMNAS_PARTIDAS = ["codigo", "nombre", "unidad", "metrica", "factor", "condicion", "fuente"]
COLUMNAS_RENDIMIENTOS = ["partida", "insumo", "cantidad"]
CATEGORIAS = ("Material Base", "Acabado", "Instalaciones", "Mano de Obra", "Equipo")
CONFIANZAS = ("alta", "media", "baja")
UNIDADES = (
    "Bolsa 50kg", "Bolsa 25kg", "Bolsa", "Unidad", "Juego", "Punto", "m3", "m2", "Metro",
    "kg", "Varilla 12m", "pie2", "Galón", "Día",
)
ARCHIVOS = ("precios.csv", "cotizaciones.csv", "partidas.csv", "rendimientos.csv", "parametros.csv")


class CatalogoInvalido(ValueError):
    """Un CSV tiene un dato que no se puede cargar."""


def _leer_csv(ruta, columnas=(), opcional=False):
    ruta = Path(ruta)
    if opcional and not ruta.exists():
        return []
    with open(ruta, newline="", encoding="utf-8-sig") as archivo:
        lector = csv.DictReader(archivo)
        filas = list(lector)
        faltantes = set(columnas) - set(lector.fieldnames or ())
    if faltantes:
        raise CatalogoInvalido(f"{ruta.name}: faltan columnas: {', '.join(sorted(faltantes))}")
    for linea, fila in enumerate(filas, start=2):
        # Pasa al escribir un decimal con coma (3,09): el CSV lo parte en dos columnas.
        if None in fila:
            raise CatalogoInvalido(
                f"{ruta.name}, línea {linea}: sobran columnas. Usa punto decimal y comillas si el texto lleva comas"
            )
    return [{clave: (valor or "").strip() for clave, valor in fila.items()} for fila in filas]


def _decimal(fila, columna, linea, minimo=0.0, maximo=None, archivo="precios.csv"):
    try:
        valor = float(fila.get(columna) or "")
    except ValueError:
        raise CatalogoInvalido(f"{archivo}, línea {linea}: '{columna}' debe ser un número con punto decimal") from None
    if not minimo <= valor <= (maximo if maximo is not None else float("inf")):
        raise CatalogoInvalido(f"{archivo}, línea {linea}: '{columna}' está fuera de rango")
    return valor


def _fecha(fila, columna, linea, archivo):
    try:
        date.fromisoformat(fila[columna])
    except ValueError:
        raise CatalogoInvalido(f"{archivo}, línea {linea}: '{columna}' debe tener el formato AAAA-MM-DD") from None
    return fila[columna]


def _obligatorios(fila, columnas, linea, archivo):
    for columna in columnas:
        if not fila.get(columna):
            raise CatalogoInvalido(f"{archivo}, línea {linea}: falta '{columna}'")


def leer_precios(ruta):
    filas = _leer_csv(ruta, COLUMNAS_PRECIOS)
    if not filas:
        raise CatalogoInvalido("El archivo de precios está vacío")
    items, codigos = [], set()
    for linea, fila in enumerate(filas, start=2):
        item = {columna: fila.get(columna, "") for columna in COLUMNAS_PRECIOS}
        _obligatorios(item, ("codigo", "categoria", "nombre", "unidad", "fuente", "fecha_precio", "confianza"), linea, "precios.csv")
        if item["categoria"] not in CATEGORIAS:
            raise CatalogoInvalido(f"precios.csv, línea {linea}: categoría desconocida '{item['categoria']}'")
        if item["unidad"] not in UNIDADES:
            raise CatalogoInvalido(f"precios.csv, línea {linea}: unidad desconocida '{item['unidad']}' (usa: {', '.join(UNIDADES)})")
        if item["confianza"] not in CONFIANZAS:
            raise CatalogoInvalido(f"precios.csv, línea {linea}: 'confianza' debe ser alta, media o baja")
        if item["codigo"] in codigos:
            raise CatalogoInvalido(f"precios.csv, línea {linea}: código repetido '{item['codigo']}'")
        codigos.add(item["codigo"])
        _fecha(item, "fecha_precio", linea, "precios.csv")
        item["precio_bs"] = _decimal(fila, "precio_bs", linea)
        item["sensibilidad_dolar"] = _decimal(fila, "sensibilidad_dolar", linea, 0, 1)
        item["tipo_cambio"] = _decimal(fila, "tipo_cambio", linea, 0.01) if item["tipo_cambio"] else None
        items.append(item)
    return items


def leer_cotizaciones(ruta, codigos):
    cotizaciones = []
    for linea, fila in enumerate(_leer_csv(ruta, COLUMNAS_COTIZACIONES, opcional=True), start=2):
        _obligatorios(fila, ("insumo", "proveedor", "fecha"), linea, "cotizaciones.csv")
        if fila["insumo"] not in codigos:
            raise CatalogoInvalido(f"cotizaciones.csv, línea {linea}: el insumo '{fila['insumo']}' no está en precios.csv")
        cotizaciones.append({
            "insumo": fila["insumo"],
            "proveedor": fila["proveedor"],
            "precio_bs": _decimal(fila, "precio_bs", linea, 0.01, archivo="cotizaciones.csv"),
            "fecha": _fecha(fila, "fecha", linea, "cotizaciones.csv"),
            "referencia": fila.get("referencia", ""),
        })
    return cotizaciones


def aplicar_cotizaciones(items, cotizaciones):
    """El precio de un insumo con cotizaciones es la mediana de la última de cada proveedor."""
    ultimas = {}
    for cotizacion in cotizaciones:
        clave = (cotizacion["insumo"], cotizacion["proveedor"])
        if clave not in ultimas or cotizacion["fecha"] >= ultimas[clave]["fecha"]:
            ultimas[clave] = cotizacion
    for item in items:
        propias = [c for (insumo, _), c in ultimas.items() if insumo == item["codigo"]]
        if not propias:
            continue
        proveedores = sorted(c["proveedor"] for c in propias)
        item.update(
            precio_bs=round(statistics.median(c["precio_bs"] for c in propias), 2),
            fecha_precio=max(c["fecha"] for c in propias),
            fuente=f"Mediana de {len(propias)} cotización(es): {', '.join(proveedores)}",
            tipo_cambio=None,
            confianza="alta" if len(propias) >= 2 else item["confianza"],
        )
    return items


def leer_partidas(carpeta, codigos):
    partidas, por_codigo = [], {}
    for linea, fila in enumerate(_leer_csv(Path(carpeta) / "partidas.csv", COLUMNAS_PARTIDAS), start=2):
        _obligatorios(fila, ("codigo", "nombre", "unidad", "metrica", "fuente"), linea, "partidas.csv")
        if fila["codigo"] in por_codigo:
            raise CatalogoInvalido(f"partidas.csv, línea {linea}: código repetido '{fila['codigo']}'")
        if fila["metrica"] not in metrado.METRICAS:
            raise CatalogoInvalido(f"partidas.csv, línea {linea}: métrica desconocida '{fila['metrica']}'")
        if fila["condicion"]:
            campo, _, valor = fila["condicion"].partition("=")
            if valor not in metrado.TIPOS.get(campo, ()):
                raise CatalogoInvalido(f"partidas.csv, línea {linea}: condición inválida '{fila['condicion']}'")
        partida = {columna: fila[columna] for columna in COLUMNAS_PARTIDAS}
        partida["factor"] = _decimal(fila, "factor", linea, 1e-6, archivo="partidas.csv")
        partida["componentes"] = []
        partidas.append(partida)
        por_codigo[partida["codigo"]] = partida

    for linea, fila in enumerate(_leer_csv(Path(carpeta) / "rendimientos.csv", COLUMNAS_RENDIMIENTOS), start=2):
        partida = por_codigo.get(fila["partida"])
        if partida is None:
            raise CatalogoInvalido(f"rendimientos.csv, línea {linea}: la partida '{fila['partida']}' no está en partidas.csv")
        if fila["insumo"] not in codigos:
            raise CatalogoInvalido(f"rendimientos.csv, línea {linea}: el insumo '{fila['insumo']}' no está en precios.csv")
        if any(c["insumo"] == fila["insumo"] for c in partida["componentes"]):
            raise CatalogoInvalido(f"rendimientos.csv, línea {linea}: insumo repetido en la partida '{fila['partida']}'")
        cantidad = _decimal(fila, "cantidad", linea, 1e-6, archivo="rendimientos.csv")
        partida["componentes"].append({"insumo": fila["insumo"], "cantidad": cantidad})
    for partida in partidas:
        if not partida["componentes"]:
            raise CatalogoInvalido(f"rendimientos.csv: la partida '{partida['codigo']}' no tiene rendimientos")
    return partidas


def _cotizacion_en(historico, fecha):
    """Cotización del día indicado o, si falta, la del día anterior más cercano."""
    anteriores = [dia for dia in historico if dia <= fecha]
    return historico[max(anteriores)] if anteriores else None


def version_esquema(ruta_db):
    """user_version de la base; 0 si no existe o es anterior al versionado."""
    if not Path(ruta_db).exists():
        return 0
    with closing(sqlite3.connect(ruta_db)) as conexion:
        return conexion.execute("PRAGMA user_version").fetchone()[0]


def version_catalogo(carpeta):
    """Huella de los CSV: identifica con qué datos se calculó un presupuesto."""
    huella = hashlib.sha256()
    for nombre in ARCHIVOS:
        ruta = Path(carpeta) / nombre
        if ruta.exists():
            huella.update(nombre.encode() + b"\0" + ruta.read_bytes())
    return huella.hexdigest()[:12]


def _leer_parametros(carpeta):
    return [
        (fila.get("clave", ""), _decimal(fila, "valor", linea, archivo="parametros.csv"), fila.get("descripcion", ""))
        for linea, fila in enumerate(_leer_csv(Path(carpeta) / "parametros.csv", ("clave", "valor", "descripcion")), start=2)
    ]


def sincronizar(ruta_db, tipo_cambio_actual=None, historico=None, carpeta=CARPETA_DB):
    """Crea las tablas si faltan y aplica los CSV. Devuelve un resumen de cambios.

    A cada precio nuevo se le asocia el dólar de su fecha: la columna 'tipo_cambio' del CSV,
    si no el valor de 'historico' ({"AAAA-MM-DD": Bs por USD}) y si no 'tipo_cambio_actual'
    (por defecto, el parámetro 'tipo_cambio_respaldo').
    """
    carpeta = Path(carpeta)
    # Todo se valida antes de abrir la base para no dejarla a medio cargar.
    items = leer_precios(carpeta / "precios.csv")
    codigos = {item["codigo"] for item in items}
    cotizaciones = leer_cotizaciones(carpeta / "cotizaciones.csv", codigos)
    aplicar_cotizaciones(items, cotizaciones)
    partidas = leer_partidas(carpeta, codigos)
    parametros = _leer_parametros(carpeta)
    respaldo = dict((clave, valor) for clave, valor, _ in parametros).get("tipo_cambio_respaldo")
    if not respaldo:
        raise CatalogoInvalido("Falta 'tipo_cambio_respaldo' en parametros.csv")
    tipo_cambio_actual = tipo_cambio_actual or respaldo
    resumen = {
        "nuevos": 0, "actualizados": 0, "desactivados": 0, "total": len(items),
        "partidas": len(partidas), "cotizaciones": len(cotizaciones),
    }

    with closing(sqlite3.connect(ruta_db)) as conexion, conexion:
        conexion.execute("PRAGMA foreign_keys = ON")
        existe = conexion.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'items_construccion'").fetchone()
        if existe and conexion.execute("PRAGMA user_version").fetchone()[0] != VERSION_ESQUEMA:
            raise CatalogoInvalido(f"{Path(ruta_db).name} es de una versión anterior. Bórrala y vuelve a ejecutar.")
        conexion.executescript((carpeta / "schema.sql").read_text(encoding="utf-8"))
        conexion.executemany(
            "INSERT INTO parametros (clave, valor, descripcion) VALUES (?, ?, ?) "
            "ON CONFLICT (clave) DO UPDATE SET valor = excluded.valor, descripcion = excluded.descripcion",
            parametros,
        )
        for item in items:
            _guardar_item(conexion, item, historico, tipo_cambio_actual, resumen)
        marcas = ",".join("?" * len(codigos))
        # Lo que ya no está en el CSV se desactiva para conservar su historial.
        resumen["desactivados"] = conexion.execute(
            f"UPDATE items_construccion SET activo = 0 WHERE activo = 1 AND codigo NOT IN ({marcas})", list(codigos)
        ).rowcount
        _guardar_partidas(conexion, partidas)
        conexion.execute("DELETE FROM cotizaciones")
        conexion.executemany(
            "INSERT INTO cotizaciones (item_id, proveedor, precio_bs, fecha, referencia) "
            "SELECT id, ?, ?, ?, ? FROM items_construccion WHERE codigo = ?",
            [(c["proveedor"], c["precio_bs"], c["fecha"], c["referencia"], c["insumo"]) for c in cotizaciones],
        )
        conexion.executemany(
            "INSERT INTO metadatos (clave, valor) VALUES (?, ?) ON CONFLICT (clave) DO UPDATE SET valor = excluded.valor",
            [("version_catalogo", version_catalogo(carpeta)), ("sincronizado_en", datetime.now(timezone.utc).isoformat(timespec="seconds"))],
        )
    return resumen


def _guardar_item(conexion, item, historico, tipo_cambio_actual, resumen):
    actual = conexion.execute(
        "SELECT id, precio_unitario, fecha_precio, tipo_cambio_ref FROM items_construccion WHERE codigo = ?",
        (item["codigo"],),
    ).fetchone()
    mismo_precio = actual is not None and float(actual[1]) == item["precio_bs"] and actual[2] == item["fecha_precio"]
    # Sin cotización en el CSV ni en el histórico se conserva la que ya tenía el precio.
    referencia = (
        item["tipo_cambio"]
        or _cotizacion_en(historico or {}, item["fecha_precio"])
        or (float(actual[3]) if mismo_precio else tipo_cambio_actual)
    )
    cambio_precio = not mismo_precio or float(actual[3]) != referencia
    datos = (
        item["categoria"], item["nombre"], item["unidad"], item["precio_bs"], referencia,
        item["sensibilidad_dolar"], item["fuente"], item["fecha_precio"], item["confianza"],
    )
    if actual is None:
        item_id = conexion.execute(
            "INSERT INTO items_construccion (categoria, nombre, unidad, precio_unitario, tipo_cambio_ref, "
            "sensibilidad_dolar, fuente, fecha_precio, confianza, codigo) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (*datos, item["codigo"]),
        ).lastrowid
        resumen["nuevos"] += 1
    else:
        item_id = actual[0]
        conexion.execute(
            "UPDATE items_construccion SET categoria = ?, nombre = ?, unidad = ?, precio_unitario = ?, "
            "tipo_cambio_ref = ?, sensibilidad_dolar = ?, fuente = ?, fecha_precio = ?, confianza = ?, activo = 1 "
            "WHERE id = ?",
            (*datos, item_id),
        )
        resumen["actualizados"] += cambio_precio
    if cambio_precio:
        conexion.execute(
            "INSERT INTO historial_precios (item_id, precio_unitario, tipo_cambio_ref, fuente, fecha_precio) "
            "VALUES (?, ?, ?, ?, ?)",
            (item_id, item["precio_bs"], referencia, item["fuente"], item["fecha_precio"]),
        )


def _guardar_partidas(conexion, partidas):
    for partida in partidas:
        conexion.execute(
            "INSERT INTO partidas (codigo, nombre, unidad, metrica, factor, condicion, fuente) VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (codigo) DO UPDATE SET nombre = excluded.nombre, unidad = excluded.unidad, "
            "metrica = excluded.metrica, factor = excluded.factor, condicion = excluded.condicion, "
            "fuente = excluded.fuente, activo = 1",
            tuple(partida[columna] for columna in COLUMNAS_PARTIDAS),
        )
    codigos = [partida["codigo"] for partida in partidas]
    marcas = ",".join("?" * len(codigos))
    conexion.execute(f"UPDATE partidas SET activo = 0 WHERE codigo NOT IN ({marcas})", codigos)
    conexion.execute("DELETE FROM rendimientos")
    conexion.executemany(
        "INSERT INTO rendimientos (partida_id, item_id, cantidad) "
        "SELECT p.id, i.id, ? FROM partidas p, items_construccion i WHERE p.codigo = ? AND i.codigo = ?",
        [(c["cantidad"], partida["codigo"], c["insumo"]) for partida in partidas for c in partida["componentes"]],
    )
