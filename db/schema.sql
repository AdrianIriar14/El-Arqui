-- Estructura de arqui.db. Los datos se cargan desde los CSV de esta carpeta
-- con scripts/actualizar_precios.py. Si cambias esta estructura, sube VERSION_ESQUEMA
-- en catalogo.py y el user_version del final.

-- Insumos: materiales, acabados, instalaciones, mano de obra y equipo (db/precios.csv).
CREATE TABLE IF NOT EXISTS items_construccion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    categoria TEXT NOT NULL CHECK (categoria IN ('Material Base', 'Acabado', 'Instalaciones', 'Mano de Obra', 'Equipo')),
    nombre TEXT NOT NULL,
    unidad TEXT NOT NULL,
    precio_unitario NUMERIC NOT NULL CHECK (precio_unitario >= 0),
    -- Bs por dólar (paralelo) vigente cuando se registró el precio.
    tipo_cambio_ref NUMERIC NOT NULL CHECK (tipo_cambio_ref > 0),
    -- Parte del precio que sigue al dólar: 0 = nada, 1 = todo.
    sensibilidad_dolar NUMERIC NOT NULL DEFAULT 0 CHECK (sensibilidad_dolar BETWEEN 0 AND 1),
    fuente TEXT NOT NULL,
    fecha_precio TEXT NOT NULL,
    -- alta: cotización de Santa Cruz; media: estimado local; baja: rango nacional o sin verificar.
    confianza TEXT NOT NULL CHECK (confianza IN ('alta', 'media', 'baja')),
    activo INTEGER NOT NULL DEFAULT 1
);

-- Cada cambio de precio queda registrado aquí.
CREATE TABLE IF NOT EXISTS historial_precios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES items_construccion (id),
    precio_unitario NUMERIC NOT NULL,
    tipo_cambio_ref NUMERIC NOT NULL,
    fuente TEXT NOT NULL,
    fecha_precio TEXT NOT NULL,
    registrado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Cotizaciones por proveedor (db/cotizaciones.csv). El precio vigente es la mediana.
CREATE TABLE IF NOT EXISTS cotizaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES items_construccion (id),
    proveedor TEXT NOT NULL,
    precio_bs NUMERIC NOT NULL CHECK (precio_bs > 0),
    fecha TEXT NOT NULL,
    referencia TEXT NOT NULL DEFAULT ''
);

-- Partidas de obra (db/partidas.csv): cantidad = métrica de la vivienda × factor.
CREATE TABLE IF NOT EXISTS partidas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    unidad TEXT NOT NULL,
    metrica TEXT NOT NULL,
    factor NUMERIC NOT NULL CHECK (factor > 0),
    -- Vacía o "campo=valor" (por ejemplo tipo_cubierta=teja).
    condicion TEXT NOT NULL DEFAULT '',
    fuente TEXT NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1
);

-- Rendimientos (db/rendimientos.csv): insumo que consume una unidad de partida.
CREATE TABLE IF NOT EXISTS rendimientos (
    partida_id INTEGER NOT NULL REFERENCES partidas (id),
    item_id INTEGER NOT NULL REFERENCES items_construccion (id),
    cantidad NUMERIC NOT NULL CHECK (cantidad > 0),
    PRIMARY KEY (partida_id, item_id)
);

-- Cotizaciones del dólar consultadas por el servidor (Bs por USD).
CREATE TABLE IF NOT EXISTS tipos_cambio (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consultado_en TEXT NOT NULL,
    oficial NUMERIC,
    paralelo NUMERIC NOT NULL CHECK (paralelo > 0),
    fuente TEXT NOT NULL
);

-- Valores configurables (db/parametros.csv).
CREATE TABLE IF NOT EXISTS parametros (
    clave TEXT PRIMARY KEY,
    valor NUMERIC NOT NULL,
    descripcion TEXT NOT NULL
);

-- Datos de la última carga (versión del catálogo, fecha).
CREATE TABLE IF NOT EXISTS metadatos (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

-- Medidas que la IA leyó de cada imagen. La misma imagen reutiliza su análisis.
CREATE TABLE IF NOT EXISTS analisis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    imagen_sha256 TEXT NOT NULL,
    modelo TEXT NOT NULL,
    version_prompt TEXT NOT NULL,
    respuesta_ia TEXT NOT NULL,
    medidas TEXT NOT NULL,
    creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (imagen_sha256, modelo, version_prompt)
);

-- Cada presupuesto entregado, con el dólar y la versión del catálogo usados.
CREATE TABLE IF NOT EXISTS presupuestos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analisis_id INTEGER NOT NULL REFERENCES analisis (id),
    creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tipo_cambio NUMERIC,
    version_catalogo TEXT NOT NULL,
    total NUMERIC NOT NULL,
    total_usd NUMERIC,
    costo_m2 NUMERIC NOT NULL,
    resultado TEXT NOT NULL
);

PRAGMA user_version = 3;
