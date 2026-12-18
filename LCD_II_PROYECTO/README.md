# Books E-commerce Pipeline

Pipeline de **ingesta automatizada** de datos de libros y ventas, pensado para análisis de e-commerce y marketing. Extrae datos de archivos, APIs REST y web scraping, valida cada extracción y guarda el resultado en **Parquet particionado por fuente y fecha**, listo para las etapas de transformación (Data Wrangling) y de visualización en una Data App.

> Estado: **ingesta, transformación y Data App completadas y desplegadas en un entorno local** (http://localhost:8501). La publicación en Streamlit Community Cloud es una mejora opcional.

## Fuentes implementadas

| Fuente (`configs/sources.toml`) | Tipo | Conector | Requiere |
|---|---|---|---|
| `kaggle_books_sold` | Archivo CSV local | `CsvSource` | Descarga manual del Books Sold Dataset |
| `openlibrary_marketing` | API REST (JSON, paginada) | `OpenLibrarySource` | Internet (sin API key) |
| `books_toscrape` | Web scraping (HTML + BeautifulSoup) | `BooksToScrapeSource` | Internet |
| `s3_books_archive` | Nube (Amazon S3) | `S3CsvSource` | `boto3` + credenciales AWS (deshabilitada por defecto) |

Todas las fuentes cumplen el mismo contrato (`bookpipe.base.Source`): `extract()` devuelve un DataFrame con columnas en `snake_case`, o lanza `SourceError`.

## Arquitectura

```
configs/sources.toml ──► ingest.py ──► Conector (CSV | API | Scraper | S3)
                              │                 │
                              │          validation.py (vacío / columnas requeridas)
                              ▼
                 storage.py ──► data/raw/<fuente>/dt=AAAA-MM-DD/part-*.parquet
                              └► data/raw/_runs.jsonl   (auditoría por ejecución)
```

- **Reintentos** con backoff exponencial ante 429 y 5xx (`http_client.py`).
- **Fallo aislado**: si una fuente falla, las demás se ejecutan igual; el proceso termina con código 1.
- **Metadatos** por fila: `_source`, `_ingested_at`, `_batch_id` (trazabilidad).
- **Scraping respetuoso**: pausa configurable entre páginas (`delay_seconds`).

## Estructura

```
books-ecommerce-pipeline/
├── configs/sources.toml        # catálogo de fuentes (activar/desactivar aquí)
├── data/ejemplos/              # CSV modelo para la carga desde la app (ventas inventadas)
├── data/landing/               # CSV descargado de Kaggle (no se versiona en Git)
├── src/bookpipe/
│   ├── base.py                 # contrato Source + normalización de columnas
│   ├── http_client.py          # sesión con reintentos
│   ├── csv_source.py           # archivos locales
│   ├── api_source.py           # Open Library (API REST)
│   ├── scraper_source.py       # books.toscrape.com
│   ├── cloud_source.py         # S3
│   ├── validation.py           # reglas mínimas de calidad
│   ├── storage.py              # Parquet particionado
│   ├── ingest.py               # orquestador y CLI
│   ├── transform.py            # limpieza, reglas de negocio y reporte de calidad
│   ├── upload.py               # carga de un CSV desde la Data App
│   └── insights.py             # conclusiones del dashboard, calculadas con los datos filtrados
├── app/streamlit_app.py        # Data App
├── .streamlit/config.toml      # colores y tamaños de la Data App
└── tests/                      # 41 pruebas sin red
```

## Puesta en marcha (PowerShell, Windows)

Ejecuta desde la carpeta del proyecto.

```powershell
python --version
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e .
```

Requiere Python 3.11 o superior. La última línea instala el paquete `bookpipe`; sin ella los comandos `python -m bookpipe...` no funcionan.

> Si `python -m venv .venv` falla, omite las líneas 2 y 3 y usa la instalación de usuario.

## Validación paso a paso

**Paso 1 — Pruebas unitarias (sin red):**

```powershell
python -m pytest -v
```

Resultado esperado: `41 passed`.

**Paso 2 — Ingesta de las fuentes en línea:**

```powershell
python -m bookpipe.ingest --config configs/sources.toml --only books_toscrape openlibrary_marketing
```

Resultado esperado: estado `ok` para ambas, unas 60 filas del scraper y unas 200 de Open Library. Si `data/raw` no se puede escribir por la longitud de ruta de Windows, usa `--output C:\datos\raw` con una carpeta corta.

**Paso 3 — Ingesta del CSV de Kaggle:**

1. Descarga el Books Sold Dataset desde Kaggle (requiere sesión en tu cuenta): https://www.kaggle.com/datasets/shilpikulshrestha/books-sold-dataset
2. Colócalo como `data\landing\Kaggle_Books-Selling-Records-.csv` (el nombre que usa `configs/sources.toml`).
3. Inspecciona su esquema real antes de fijar `required_columns` en `configs/sources.toml`:

```powershell
python -c "import pandas as pd; df = pd.read_csv('data/landing/Kaggle_Books-Selling-Records-.csv'); print(df.shape); print(df.dtypes.to_string()); print(df.head(3).to_string())"
```

4. Ejecuta la ingesta:

```powershell
python -m bookpipe.ingest --config configs/sources.toml --only kaggle_books_sold
```

**Paso 4 — Validar el Parquet generado:**

```powershell
python -c "import pandas as pd, glob; f=glob.glob('data/raw/**/*.parquet', recursive=True); df=pd.concat(map(pd.read_parquet, f)); print(len(f), 'archivos'); print(df.groupby('_source').size())"
```

**Paso 5 — Auditoría de la última ejecución:**

```powershell
Get-Content data\raw\_runs.jsonl -Tail 1
```

**Paso 6 — Código de salida** (0 = todo bien; 1 = alguna fuente falló):

```powershell
python -m bookpipe.ingest --config configs/sources.toml --only books_toscrape; echo "exit=$LASTEXITCODE"
```

## Añadir una fuente nueva

1. Crea `src/bookpipe/mi_fuente.py` con una clase que herede de `Source` e implemente `extract()`.
2. Regístrala en `build_source()` de `ingest.py`.
3. Añade una tabla `[sources.mi_fuente]` en `configs/sources.toml`.
4. Escribe una prueba sin red en `tests/` usando una sesión o un cliente falso.

## Transformación y calidad

```powershell
python -m bookpipe.transform
```

Lee `data/raw/` y escribe los catálogos limpios de la API y del scraping, `data/processed/ventas_limpias.parquet` y `data/processed/reporte_calidad.json`. El reporte cuenta duplicados, fechas no válidas, categorías y estados corregidos, incumplimientos de reglas de negocio y precios atípicos marcados.

Usa la última ingesta de cada fuente: para cambiar de datos, reemplaza el CSV de `data/landing` y repite la ingesta y la transformación. Con `--acumular` une todas las ingestas de ventas guardadas en `data/raw`.

## Data App (Streamlit)

```powershell
python -m streamlit run app/streamlit_app.py
```

Abre http://localhost:8501. Incluye seis indicadores; filtros de periodo, categoría, estado de envío, monto del pedido y precios atípicos; y gráficos de tendencia, top de libros, categorías y estados. La pestaña «Catálogos externos» muestra los datos de Open Library y del web scraping.

### Cargar un CSV desde la app

En la pestaña «Cargar datos»:

1. Descarga uno de los dos archivos de ejemplo (rupias o soles) para ver las columnas necesarias.
2. Sube tu CSV (separado por coma o punto y coma, fechas en formato mm/dd/aaaa).
3. Elige si reemplaza los datos actuales o los suma, y pulsa «Procesar archivo».

La carga dura mientras la página esté abierta y no modifica los archivos del proyecto.

Archivos de prueba en `data/ejemplos/` (ventas inventadas):

- `ventas_2020_prueba.csv`: 320 filas en INR, de las que 20 repiten pedidos de diciembre de 2019. Con «Sumar el archivo» el total pasa de 3 480 a 3 780 pedidos.
- `ventas_ejemplo.csv`: 120 filas en PEN. Solo sirve con «Reemplazarlos», porque no se suman monedas distintas.

## Despliegue

La Data App se despliega en un entorno local: entorno virtual de Python, dependencias de `requirements.txt` y `python -m streamlit run app/streamlit_app.py`. Las capturas de la carpeta `evidencias/` muestran su funcionamiento.

### Opcional: Streamlit Community Cloud

1. Sube el proyecto a un repositorio de GitHub. `data/processed/ventas_limpias.parquet` debe estar incluido.
2. En share.streamlit.io, crea una app desde el repositorio, con archivo principal `app/streamlit_app.py`.
3. Verifica que el repositorio tenga `requirements.txt`.

## Próximos pasos

- Actualizar el dataset con datos recientes y programar la ingesta periódica.
- Comparación entre periodos en la Data App.

## Notas de uso responsable

- Los datos de books.toscrape.com son de práctica; no representan ventas reales.
- Open Library se consulta con una cabecera `User-Agent` identificable y paginación acotada.
- Revisa los términos de uso de cada fuente antes de automatizar consultas en producción.
