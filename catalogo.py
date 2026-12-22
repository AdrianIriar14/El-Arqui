"""Carga el catálogo de precios desde db/precios.csv hacia SQLite, guardando el historial."""
import csv
import sqlite3
from datetime import date
from contextlib import closing
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CARPETA_DB = BASE_DIR / "db"
COLUMNAS_PRECIOS = [
    "codigo", "categoria", "nombre", "unidad", "precio_bs",
    "sensibilidad_dolar", "fuente", "fecha_precio", "tipo_cambio",
]
CATEGORIAS = ("Material Base", "Acabado", "Instalaciones", "Mano de Obra")


class CatalogoInvalido(ValueError):
    """El CSV tiene un dato que no se puede cargar."""


def _leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8-sig") as archivo:
        filas = list(csv.DictReader(archivo))
    for linea, fila in enumerate(filas, start=2):
        # Pasa al escribir un decimal con coma (3,09): el CSV lo parte en dos columnas.
        if None in fila:
            raise CatalogoInvalido(
                f"{Path(ruta).name}, línea {linea}: sobran columnas. Usa punto decimal y comillas si el texto lleva comas"
            )
    return filas


def _decimal(fila, columna, linea, minimo=0.0, maximo=None):
    texto = (fila.get(columna) or "").strip()
    try:
        valor = float(texto)
    except ValueError:
        raise CatalogoInvalido(f"Línea {linea}: '{columna}' debe ser un número con punto decimal") from None
    if not minimo <= valor <= (maximo if maximo is not None else float("inf")):
        raise CatalogoInvalido(f"Línea {linea}: '{columna}' está fuera de rango")
    return valor


def leer_precios(ruta):
    filas = _leer_csv(ruta)
    if not filas:
        raise CatalogoInvalido("El archivo de precios está vacío")
    faltantes = set(COLUMNAS_PRECIOS) - set(filas[0])
    if faltantes:
        raise CatalogoInvalido(f"Faltan columnas: {', '.join(sorted(faltantes))}")

    items, codigos = [], set()
    for linea, fila in enumerate(filas, start=2):
        item = {columna: (fila.get(columna) or "").strip() for columna in COLUMNAS_PRECIOS}
        for columna in ("codigo", "categoria", "nombre", "unidad", "fuente", "fecha_precio"):
            if not item[columna]:
                raise CatalogoInvalido(f"Línea {linea}: falta '{columna}'")
        if item["categoria"] not in CATEGORIAS:
            raise CatalogoInvalido(f"Línea {linea}: categoría desconocida '{item['categoria']}'")
        if item["codigo"] in codigos:
            raise CatalogoInvalido(f"Línea {linea}: código repetido '{item['codigo']}'")
        codigos.add(item["codigo"])
        try:
            date.fromisoformat(item["fecha_precio"])
        except ValueError:
            raise CatalogoInvalido(f"Línea {linea}: 'fecha_precio' debe tener el formato AAAA-MM-DD") from None
        item["precio_bs"] = _decimal(fila, "precio_bs", linea)
        item["sensibilidad_dolar"] = _decimal(fila, "sensibilidad_dolar", linea, 0, 1)
        item["tipo_cambio"] = _decimal(fila, "tipo_cambio", linea, 0.01) if item["tipo_cambio"] else None
        items.append(item)
    return items


def _cotizacion_en(historico, fecha):
    """Cotización del día indicado o, si falta, la del día anterior más cercano."""
    anteriores = [dia for dia in historico if dia <= fecha]
    return historico[max(anteriores)] if anteriores else None


def sincronizar(ruta_db, tipo_cambio_actual=None, historico=None, carpeta=CARPETA_DB):
    """Crea las tablas si faltan y aplica los CSV. Devuelve un resumen de cambios.

    A cada precio nuevo se le asocia el dólar de su fecha: la columna 'tipo_cambio' del CSV,
    si no el valor de 'historico' ({"AAAA-MM-DD": Bs por USD}) y si no 'tipo_cambio_actual'
    (por defecto, el parámetro 'tipo_cambio_respaldo').
    """
    carpeta = Path(carpeta)
    items = leer_precios(carpeta / "precios.csv")
    # Todo se valida antes de abrir la base para no dejarla a medio crear.
    parametros = [
        ((fila.get("clave") or "").strip(), _decimal(fila, "valor", linea), (fila.get("descripcion") or "").strip())
        for linea, fila in enumerate(_leer_csv(carpeta / "parametros.csv"), start=2)
    ]
    respaldo = dict((clave, valor) for clave, valor, _ in parametros).get("tipo_cambio_respaldo")
    if not respaldo:
        raise CatalogoInvalido("Falta 'tipo_cambio_respaldo' en parametros.csv")
    tipo_cambio_actual = tipo_cambio_actual or respaldo
    resumen = {"nuevos": 0, "actualizados": 0, "desactivados": 0, "total": len(items)}

    with closing(sqlite3.connect(ruta_db)) as conexion, conexion:
        columnas = {fila[1] for fila in conexion.execute("PRAGMA table_info(items_construccion)")}
        if columnas and "codigo" not in columnas:
            raise CatalogoInvalido(f"{Path(ruta_db).name} es de una versión anterior. Bórrala y vuelve a ejecutar.")
        conexion.executescript((carpeta / "schema.sql").read_text(encoding="utf-8"))
        conexion.executemany(
            "INSERT INTO parametros (clave, valor, descripcion) VALUES (?, ?, ?) "
            "ON CONFLICT (clave) DO UPDATE SET valor = excluded.valor, descripcion = excluded.descripcion",
            parametros,
        )

        for item in items:
            actual = conexion.execute(
                "SELECT id, precio_unitario, fecha_precio, tipo_cambio_ref FROM items_construccion WHERE codigo = ?",
                (item["codigo"],),
            ).fetchone()
            mismo_precio = (
                actual is not None
                and float(actual[1]) == item["precio_bs"]
                and actual[2] == item["fecha_precio"]
            )
            # Sin cotización en el CSV ni en el histórico se conserva la que ya tenía el precio.
            referencia = (
                item["tipo_cambio"]
                or _cotizacion_en(historico or {}, item["fecha_precio"])
                or (float(actual[3]) if mismo_precio else tipo_cambio_actual)
            )
            cambio_precio = not mismo_precio or float(actual[3]) != referencia
            datos = (
                item["categoria"], item["nombre"], item["unidad"], item["precio_bs"], referencia,
                item["sensibilidad_dolar"], item["fuente"], item["fecha_precio"],
            )
            if actual is None:
                item_id = conexion.execute(
                    "INSERT INTO items_construccion (categoria, nombre, unidad, precio_unitario, tipo_cambio_ref, "
                    "sensibilidad_dolar, fuente, fecha_precio, codigo) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (*datos, item["codigo"]),
                ).lastrowid
                resumen["nuevos"] += 1
            else:
                item_id = actual[0]
                conexion.execute(
                    "UPDATE items_construccion SET categoria = ?, nombre = ?, unidad = ?, precio_unitario = ?, "
                    "tipo_cambio_ref = ?, sensibilidad_dolar = ?, fuente = ?, fecha_precio = ?, activo = 1 "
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

        # Los ítems que ya no están en el CSV se desactivan para conservar su historial.
        codigos = [item["codigo"] for item in items]
        marcas = ",".join("?" * len(codigos))
        resumen["desactivados"] = conexion.execute(
            f"UPDATE items_construccion SET activo = 0 WHERE activo = 1 AND codigo NOT IN ({marcas})", codigos
        ).rowcount
    return resumen
