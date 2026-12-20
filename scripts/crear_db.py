"""Crea arqui.db desde cero a partir de db/schema.sql y db/datos.sql."""
import sqlite3
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_DB = RAIZ / "arqui.db"

RUTA_TEMPORAL = RUTA_DB.with_suffix(".db.tmp")

# Se construye en un archivo temporal para no perder la base actual si el SQL falla.
RUTA_TEMPORAL.unlink(missing_ok=True)
conexion = sqlite3.connect(RUTA_TEMPORAL)
try:
    for archivo in ("schema.sql", "datos.sql"):
        conexion.executescript((RAIZ / "db" / archivo).read_text(encoding="utf-8"))
    conexion.commit()
    total = conexion.execute("SELECT COUNT(*) FROM items_construccion").fetchone()[0]
except Exception:
    conexion.close()
    RUTA_TEMPORAL.unlink(missing_ok=True)
    raise
conexion.close()
try:
    RUTA_TEMPORAL.replace(RUTA_DB)
except OSError:
    RUTA_TEMPORAL.unlink(missing_ok=True)
    raise SystemExit("No se pudo reemplazar arqui.db. Detén el servidor Flask y vuelve a intentarlo.")
print(f"Base de datos creada en {RUTA_DB} con {total} items.")
