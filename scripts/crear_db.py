"""Crea arqui.db desde cero a partir de db/schema.sql y db/datos.sql."""
import sqlite3
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_DB = RAIZ / "arqui.db"

RUTA_DB.unlink(missing_ok=True)
with sqlite3.connect(RUTA_DB) as conexion:
    for archivo in ("schema.sql", "datos.sql"):
        conexion.executescript((RAIZ / "db" / archivo).read_text(encoding="utf-8"))
    total = conexion.execute("SELECT COUNT(*) FROM items_construccion").fetchone()[0]
print(f"Base de datos creada en {RUTA_DB} con {total} items.")
