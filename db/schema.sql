-- Catálogo de precios. Se carga desde db/precios.csv con scripts/actualizar_precios.py.
CREATE TABLE IF NOT EXISTS items_construccion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    categoria TEXT NOT NULL CHECK (categoria IN ('Material Base', 'Acabado', 'Instalaciones', 'Mano de Obra')),
    nombre TEXT NOT NULL,
    unidad TEXT NOT NULL,
    precio_unitario NUMERIC NOT NULL CHECK (precio_unitario >= 0),
    -- Bs por dólar (paralelo) vigente cuando se registró el precio.
    tipo_cambio_ref NUMERIC NOT NULL CHECK (tipo_cambio_ref > 0),
    -- Parte del precio que sigue al dólar: 0 = nada, 1 = todo.
    sensibilidad_dolar NUMERIC NOT NULL DEFAULT 0 CHECK (sensibilidad_dolar BETWEEN 0 AND 1),
    fuente TEXT NOT NULL,
    fecha_precio TEXT NOT NULL,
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

-- Cotizaciones del dólar consultadas por el servidor (Bs por USD).
CREATE TABLE IF NOT EXISTS tipos_cambio (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consultado_en TEXT NOT NULL,
    oficial NUMERIC,
    paralelo NUMERIC NOT NULL CHECK (paralelo > 0),
    fuente TEXT NOT NULL
);

-- Valores configurables. Se cargan desde db/parametros.csv.
CREATE TABLE IF NOT EXISTS parametros (
    clave TEXT PRIMARY KEY,
    valor NUMERIC NOT NULL,
    descripcion TEXT NOT NULL
);
