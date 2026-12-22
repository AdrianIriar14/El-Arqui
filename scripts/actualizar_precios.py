"""Aplica los CSV de db/ (precios, cotizaciones, partidas, rendimientos y parámetros) a arqui.db."""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import catalogo  # noqa: E402
import tipo_cambio  # noqa: E402

ruta_db = Path(os.getenv("ARQUI_DB") or RAIZ / "arqui.db")

try:
    cotizacion = tipo_cambio.consultar_apis()
    paralelo = cotizacion["paralelo"]
    print(f"Dólar paralelo hoy: Bs {paralelo} ({cotizacion['fuente']})")
except RuntimeError:
    paralelo = None
    print("No se pudo consultar el dólar; se usa el valor de respaldo de parametros.csv.")

try:
    historico = tipo_cambio.historico()
except RuntimeError:
    historico = None
    print("No se pudo consultar el histórico del dólar; los precios nuevos se asocian al dólar de hoy.")

try:
    resumen = catalogo.sincronizar(ruta_db, paralelo, historico)
except catalogo.CatalogoInvalido as problema:
    raise SystemExit(f"No se aplicó ningún cambio. {problema}")

print(
    f"{ruta_db.name}: {resumen['total']} ítems en el CSV, {resumen['nuevos']} nuevos, "
    f"{resumen['actualizados']} con precio actualizado, {resumen['desactivados']} desactivados; "
    f"{resumen['partidas']} partidas y {resumen['cotizaciones']} cotizaciones."
)
