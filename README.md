# El Arqui

Calculadora de presupuestos para arquitectura con IA.

## Descripción

Aplicación web para estimar costos de construcción de viviendas en Santa Cruz de la Sierra. La IA (Google Gemini) solo **mide** la imagen de un plano o fachada: superficie, plantas, muros, puertas, ventanas, ambientes y tipo de cubierta. Con esas medidas el servidor calcula las cantidades de cada partida de obra con rendimientos fijos (análisis de precios unitarios), aplica precios de Santa Cruz guardados en SQLite y ajustados según el dólar, suma cargas sociales y costos indirectos, y deriva el plazo de los jornales. El resultado se muestra en bolivianos y en dólares, con su nivel de confianza y una comparación con el mercado.

La misma imagen da siempre el mismo presupuesto: su medición se guarda y se reutiliza.

## Integrantes

- Adrian Pachajaya Iriarte
- Fabian Serrano Catari
- Erick Jhon Nava Cueto
- German Cesar Lozano Maldonado

## Tecnologías

- Backend: Python 3, Flask, `cs50.SQL` (SQLite3), `google-genai` (modelo `gemini-2.5-flash`)
- Frontend: HTML5, CSS3 y JavaScript

## Estructura

```
app.py                 Servidor Flask (rutas, validaciones y consulta a Gemini)
metrado.py             Validación de las medidas de la IA y métricas de la vivienda
presupuesto.py         Cálculo: partidas × rendimientos × precios, cargas e indirectos
catalogo.py            Carga de los CSV de db/ a la base de datos
tipo_cambio.py         Consulta y registro de la cotización del dólar
db/precios.csv         Insumos y precios (se edita a mano)
db/cotizaciones.csv    Cotizaciones por proveedor (opcional, se edita a mano)
db/partidas.csv        Partidas de obra y la métrica de la vivienda que usan
db/rendimientos.csv    Consumo de cada insumo por unidad de partida
db/parametros.csv      Porcentajes, cuadrilla y referencia de mercado (se edita a mano)
db/schema.sql          Estructura de las tablas
arqui.db               Base de datos SQLite (se genera sola; no se sube al repositorio)
frontend/              Todo lo que ve el usuario
  templates/index.html   Página principal
  static/css/styles.css  Estilos
  static/js/app.js       Lógica del cliente
  static/img/logo.svg    Logotipo e icono
scripts/               Utilidades (actualizar precios, verificar la clave)
tests/                 Pruebas automáticas
```

## Instalación

1. Instalar Python 3.10 o superior.
2. Crear y activar un entorno virtual (opcional pero recomendado):
   ```
   python -m venv .venv
   source .venv/bin/activate      # En Windows: .venv\Scripts\activate
   ```
3. Instalar las dependencias:
   ```
   pip install -r requirements.txt
   ```
4. Copiar `.env.example` como `.env` y colocar la clave de [Google AI Studio](https://aistudio.google.com/app/apikey):
   ```
   GEMINI_API_KEY=tu_clave
   ```
   El archivo `.env` está en `.gitignore`; nunca debe subirse al repositorio.

## Ejecución

```
flask run
```

Luego abrir http://127.0.0.1:5000 (en Codespaces, la URL del puerto 5000 que muestra la pestaña "Ports").

Para verificar que la clave funciona: `python scripts/verificar_gemini.py`

## Precios y base de datos

`arqui.db` se crea sola la primera vez que arranca el servidor, a partir de los archivos de `db/`. Si es de una versión anterior, el servidor la renombra (`arqui.v2.bak`) y crea una nueva.

| Tabla | Contenido |
|---|---|
| `items_construccion` | Insumos vigentes: precio, fecha, fuente, confianza y dólar del día en que se registró |
| `historial_precios` | Todos los precios que tuvo cada insumo |
| `cotizaciones` | Cotizaciones por proveedor de `db/cotizaciones.csv` |
| `partidas`, `rendimientos` | Partidas de obra y lo que consume cada una |
| `tipos_cambio` | Cotizaciones del dólar consultadas por el servidor |
| `parametros`, `metadatos` | Valores configurables y versión del catálogo cargado |
| `analisis` | Medidas que leyó la IA de cada imagen (por su huella SHA-256) |
| `presupuestos` | Cada presupuesto entregado, con el dólar y la versión del catálogo usados; se consulta en `/presupuestos/<id>` |

### Cómo se calcula

1. Gemini devuelve solo medidas (esquema JSON fijo, temperatura 0, semilla fija y sin razonamiento).
2. `metrado.py` las valida: corrige valores imposibles (por ejemplo, un perímetro menor que el de un cuadrado de la misma superficie) y lista cada corrección.
3. Con las medidas calcula métricas: m² de muro, de revoque, de cubierta, puntos eléctricos y sanitarios, etc.
4. Cada partida (`db/partidas.csv`) toma una métrica × `factor`; sus insumos salen de `db/rendimientos.csv`. Una `condicion` como `tipo_cubierta=teja` hace que la partida solo se use con esa cubierta.
5. A la mano de obra se le suman cargas sociales e IVA, y se agregan herramientas menores (estructura de los APU en Bolivia).
6. El plazo es `jornales ÷ (cuadrilla × días por semana)`.
7. El costo por m² se compara con `mercado_usd_m2_min` y `mercado_usd_m2_max`.

### Actualizar precios

1. Editar `db/precios.csv` (con Excel, LibreOffice o un editor de texto). Cada fila es un ítem:

   | Columna | Significado |
   |---|---|
   | `codigo` | Identificador fijo del ítem. No cambiarlo: es lo que une el precio nuevo con su historial |
   | `categoria` | `Material Base`, `Acabado`, `Instalaciones`, `Mano de Obra` o `Equipo` |
   | `nombre`, `unidad` | Lo que ve el usuario. La unidad debe ser una de las de `UNIDADES` en `catalogo.py` |
   | `precio_bs` | Precio en bolivianos, con punto decimal (`82.50`) |
   | `sensibilidad_dolar` | Parte del precio que sigue al dólar, de `0` (nada) a `1` (todo) |
   | `fuente` | De dónde salió el precio |
   | `fecha_precio` | Fecha del precio, `AAAA-MM-DD` |
   | `tipo_cambio` | Opcional: Bs por dólar de ese día. Vacío = se busca el dólar paralelo de `fecha_precio` |
   | `confianza` | `alta` (cotización en Santa Cruz), `media` (estimado local) o `baja` (rango nacional o sin verificar) |

2. Aplicar los cambios (con el servidor detenido o en marcha):
   ```
   python scripts/actualizar_precios.py
   ```

Al cambiar un precio hay que cambiar también su `fecha_precio`. Quitar una fila desactiva el ítem sin borrar su historial. Si el archivo tiene un error, el comando indica la línea y no modifica nada.

Los porcentajes de gastos generales, utilidad e impuestos se cambian igual, en `db/parametros.csv`.

### Cotizaciones por proveedor

En `db/cotizaciones.csv` se puede anotar una fila por cotización (`insumo`, `proveedor`, `precio_bs`, `fecha`, `referencia`). Si un insumo tiene cotizaciones, su precio pasa a ser la mediana de la última de cada proveedor y, con dos o más proveedores, su confianza pasa a `alta`.

### Partidas y rendimientos

Para ajustar un rendimiento (por ejemplo, ladrillos por m² de muro) se edita la cantidad en `db/rendimientos.csv` y se ejecuta el mismo comando. Cualquier código, métrica o condición inexistente se rechaza sin cambiar la base.

### Ajuste por dólar

El servidor consulta el dólar paralelo y el oficial en [paralelo.bo](https://paralelo.bo/api) y [DolarApi](https://bo.dolarapi.com) (con [dolaresabolivianos.com](https://www.dolaresabolivianos.com/docs/api) como alternativa), como máximo una vez cada 6 horas, y guarda cada cotización. Si no hay conexión usa la última guardada.

Entre una actualización del catálogo y la siguiente, cada precio se corrige así:

```
precio de hoy = precio × (1 + sensibilidad_dolar × (dólar de hoy / dólar del día del precio − 1))
```

Ejemplo: fierro a Bs 100 registrado con el dólar a Bs 10 y sensibilidad 0.9. Si el dólar sube a Bs 12 (20 %), el fierro se calcula a Bs 118.

### Costos indirectos

Sobre el costo directo (materiales, acabados, instalaciones y mano de obra) se suman, en este orden y cada uno sobre el subtotal acumulado: gastos generales, utilidad e Impuesto a las Transacciones.

## Pruebas

```
pip install -r requirements-dev.txt
python -m pytest
```

Las pruebas simulan la respuesta de la IA, por lo que no necesitan clave ni internet.

## Datos de prueba

Cualquier imagen clara (JPG, PNG o WEBP, máximo 10 MB) de una fachada o plano 2D de una casa.

## Funcionalidades

- Análisis visual automatizado de planos o fachadas mediante IA.
- Estimación estructurada (JSON) de superficie y cantidades de obra.
- Cálculo financiero separado por Materiales, Mano de Obra, Acabados, Instalaciones y costos indirectos, con total en Bs y USD, costo por m² y detalle por ítem.
- Catálogo de precios de Santa Cruz editable en CSV, con historial de precios y ajuste automático por la variación del dólar.
- Interfaz asíncrona con vista previa de la imagen y mensajes de error claros.

## Limitaciones conocidas

- Optimizado para fachadas y planos bidimensionales; no realiza cálculos estructurales ni procesa renders 3D.
- Requiere conexión a internet para comunicarse con Google Gemini.
- Las medidas las lee la IA: dos imágenes distintas del mismo plano pueden dar conteos distintos (puertas, ventanas, baños). La misma imagen siempre reutiliza su medición.
- Varios rendimientos son estimados (ver la columna `fuente` de `db/partidas.csv`); conviene validarlos con un ingeniero.
- Las referencias de mercado de constructoras incluyen diseño, supervisión y terminaciones que el cálculo no cubre, por eso el resultado suele quedar por debajo.
- Los precios del catálogo se actualizan a mano. El ajuste por dólar es una aproximación entre actualizaciones y los valores de `sensibilidad_dolar` son estimados.
- Varios precios del catálogo provienen de rangos nacionales o del catálogo inicial sin verificar (ver la columna `fuente`); conviene reemplazarlos por cotizaciones de Santa Cruz.
- El cálculo no incluye terreno, proyecto arquitectónico, supervisión, mobiliario, muros perimetrales ni conexiones de servicios.
