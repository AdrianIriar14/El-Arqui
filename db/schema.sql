CREATE TABLE IF NOT EXISTS items_construccion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    categoria TEXT NOT NULL CHECK (categoria IN ('Material Base', 'Acabado', 'Mano de Obra')),
    nombre TEXT NOT NULL UNIQUE,
    unidad TEXT NOT NULL,
    precio_unitario NUMERIC NOT NULL CHECK (precio_unitario >= 0)
);
