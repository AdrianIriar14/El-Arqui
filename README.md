# El Arqui

Calculadora de presupuestos para arquitectura con IA.

## Descripción

Aplicación web para estimar costos de construcción de viviendas en Santa Cruz de la Sierra. La IA (Google Gemini) analiza la imagen de un plano o fachada y estima los metros cuadrados y las cantidades de obra. El servidor cruza esas cantidades con una base de datos SQLite local y calcula de forma determinística el costo de materiales, mano de obra y acabados, además del tiempo de obra (1 semana por cada 15 m²).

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
arqui.db               Base de datos SQLite con los precios
db/schema.sql          Estructura de la tabla
db/datos.sql           Ítems y precios
frontend/              Todo lo que ve el usuario
  templates/index.html   Página principal
  static/css/styles.css  Estilos
  static/js/app.js       Lógica del cliente
  static/img/logo.svg    Logotipo e icono
scripts/               Utilidades (crear la base de datos, verificar la clave)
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

## Base de datos

`arqui.db` ya viene incluida. Para cambiar precios, editar `db/datos.sql` y regenerarla:

```
python scripts/crear_db.py
```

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
- Cálculo financiero separado por Materiales, Mano de Obra y Acabados, con total y detalle por ítem.
- Interfaz asíncrona con vista previa de la imagen y mensajes de error claros.

## Limitaciones conocidas

- Optimizado para fachadas y planos bidimensionales; no realiza cálculos estructurales ni procesa renders 3D.
- Requiere conexión a internet para comunicarse con Google Gemini.
- Las cantidades son una estimación de la IA y pueden variar entre imágenes similares; el resultado es referencial.
- Los precios provienen de la base de datos local y son estáticos.
