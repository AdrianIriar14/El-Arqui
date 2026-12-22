# El Arqui

Calculadora de presupuestos para arquitectura con IA.

## Descripción

Aplicación web para estimar costos de construcción de viviendas en Santa Cruz de la Sierra. La IA (Google Gemini) analiza la imagen de un plano o fachada y estima los metros cuadrados y las cantidades de obra. El servidor cruza esas cantidades con un catálogo de precios de Santa Cruz guardado en SQLite, ajusta cada precio según la variación del dólar, suma los costos indirectos y calcula el tiempo de obra (1 semana por cada 15 m²). El resultado se muestra en bolivianos y en dólares.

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
presupuesto.py         Lógica de cálculo del presupuesto
catalogo.py            Carga de los CSV de precios a la base de datos
tipo_cambio.py         Consulta y registro de la cotización del dólar
db/precios.csv         Catálogo de precios (se edita a mano)
db/parametros.csv      Porcentajes de costos indirectos (se edita a mano)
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

`arqui.db` se crea sola la primera vez que arranca el servidor, a partir de los archivos de `db/`. Tiene cuatro tablas:

| Tabla | Contenido |
|---|---|
| `items_construccion` | Catálogo vigente: precio, fecha, fuente y dólar del día en que se registró |
| `historial_precios` | Todos los precios que tuvo cada ítem |
| `tipos_cambio` | Cotizaciones del dólar consultadas por el servidor |
| `parametros` | Porcentajes de costos indirectos |

### Actualizar precios

1. Editar `db/precios.csv` (con Excel, LibreOffice o un editor de texto). Cada fila es un ítem:

   | Columna | Significado |
   |---|---|
   | `codigo` | Identificador fijo del ítem. No cambiarlo: es lo que une el precio nuevo con su historial |
   | `categoria` | `Material Base`, `Acabado`, `Instalaciones` o `Mano de Obra` |
   | `nombre`, `unidad` | Lo que ve el usuario y lo que recibe la IA |
   | `precio_bs` | Precio en bolivianos, con punto decimal (`82.50`) |
   | `sensibilidad_dolar` | Parte del precio que sigue al dólar, de `0` (nada) a `1` (todo) |
   | `fuente` | De dónde salió el precio |
   | `fecha_precio` | Fecha del precio, `AAAA-MM-DD` |
   | `tipo_cambio` | Opcional: Bs por dólar de ese día. Vacío = se busca el dólar paralelo de `fecha_precio` |

2. Aplicar los cambios (con el servidor detenido o en marcha):
   ```
   python scripts/actualizar_precios.py
   ```

Al cambiar un precio hay que cambiar también su `fecha_precio`. Quitar una fila desactiva el ítem sin borrar su historial. Si el archivo tiene un error, el comando indica la línea y no modifica nada.

Los porcentajes de gastos generales, utilidad e impuestos se cambian igual, en `db/parametros.csv`.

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
- Las cantidades son una estimación de la IA y pueden variar entre imágenes similares; el resultado es referencial.
- Los precios del catálogo se actualizan a mano. El ajuste por dólar es una aproximación entre actualizaciones y los valores de `sensibilidad_dolar` son estimados.
- Varios precios del catálogo provienen de rangos nacionales o del catálogo inicial sin verificar (ver la columna `fuente`); conviene reemplazarlos por cotizaciones de Santa Cruz.
- El catálogo no incluye terreno, proyecto arquitectónico, artefactos sanitarios, mobiliario ni conexiones de servicios.
