"""Data App: análisis de ventas de libros para e-commerce y marketing.

Ejecución local:
    streamlit run app/streamlit_app.py
Ruta de datos: variable BOOKS_DATA_PATH o data/processed/ventas_limpias.parquet.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = Path(os.environ.get("BOOKS_DATA_PATH", ROOT / "data" / "processed" / "ventas_limpias.parquet"))
REPORT_PATH = DATA_PATH.with_name("reporte_calidad.json")
EXAMPLES_DIR = ROOT / "data" / "ejemplos"
EXAMPLES = [
    ("Descargar ejemplo en rupias (INR)", "ventas_2020_prueba.csv",
     "Para **sumar** a los datos actuales: ventas de 2020, con 20 pedidos repetidos para probar el control de duplicados."),
    ("Descargar ejemplo en soles (PEN)", "ventas_ejemplo.csv",
     "Para **reemplazar** los datos actuales: 120 ventas de 2026. No se puede sumar porque usa otra moneda."),
]
PAGE_SIZE = 50
COLOR = "#2a78d6"
TABLE_COLUMNS = {"id": "ID", "order_date": "Fecha", "product_name": "Título", "author": "Autor",
                 "category": "Categoría", "ship_state": "Estado", "quantity": "Cantidad",
                 "item_price": "Precio", "total_amount": "Total", "profit_inr": "Beneficio"}
sys.path.insert(0, str(ROOT / "src"))

from bookpipe import insights  # noqa: E402
from bookpipe.base import SourceError  # noqa: E402
from bookpipe.upload import process_upload  # noqa: E402


@st.cache_data
def read_parquet(path: str, modified: float) -> pd.DataFrame:
    return pd.read_parquet(path)


def load_data(path: Path) -> pd.DataFrame:
    """Usa la caché mientras el archivo no cambie."""
    return read_parquet(str(path), path.stat().st_mtime)


def currency_of(df: pd.DataFrame) -> str:
    return str(df["currency"].iloc[0]).strip() if "currency" in df.columns else "INR"


def kpis(df: pd.DataFrame) -> dict[str, str]:
    moneda = currency_of(df)

    def money(value: float) -> str:
        return f"{moneda} {value:,.0f}"

    ventas = df["gross_sales"].sum()
    ingreso = df["total_amount"].sum()
    beneficio = df["profit_inr"].sum()
    pedidos = len(df)
    return {
        "Ingreso total": money(ingreso),
        "Pedidos": f"{pedidos:,}",
        "Unidades": f"{int(df['quantity'].sum()):,}",
        "Ticket promedio": money(ingreso / pedidos) if pedidos else "—",
        "Beneficio": money(beneficio),
        "Margen sobre ventas": f"{beneficio / ventas * 100:.1f} %" if ventas else "—",
    }


def show_insight(texto: str) -> None:
    st.info(f"**Conclusión:** {texto}".replace("$", "\\$"), icon=":material/lightbulb:")


def bars(df: pd.DataFrame, cat: str, val: str, titulo: str, formato: str, tooltip: list, horizontal: bool = False,
         titulo_cat: str | None = None, height: int = 300) -> None:
    """Barras de un solo color, en el orden recibido y con el valor escrito en cada una."""
    eje_cat = alt.Axis(labelAngle=0, labelLimit=330, title=titulo_cat, ticks=False, domain=False)
    eje_val = alt.Axis(format="~s", title=titulo, tickCount=4)
    maximo = float(df[val].max())
    escala = alt.Scale(domainMax=maximo * 1.1) if maximo > 0 else alt.Scale()  # espacio para las etiquetas
    if horizontal:
        base = alt.Chart(df).encode(y=alt.Y(f"{cat}:N", sort=None, axis=eje_cat), x=alt.X(f"{val}:Q", axis=eje_val, scale=escala))
        marcas = base.mark_bar(color=COLOR, cornerRadiusEnd=4, size=20)
        texto = base.mark_text(align="left", dx=5)
    else:
        base = alt.Chart(df).encode(x=alt.X(f"{cat}:N", sort=None, axis=eje_cat), y=alt.Y(f"{val}:Q", axis=eje_val, scale=escala))
        marcas = base.mark_bar(color=COLOR, cornerRadiusEnd=4, size=min(48, 300 // len(df)))
        texto = base.mark_text(dy=-8)
    grafico = marcas.encode(tooltip=tooltip) + texto.encode(text=alt.Text(f"{val}:Q", format=formato))
    st.altair_chart(grafico.properties(height=height), width="stretch")


def show_catalogs() -> None:
    """Datos de la API y del web scraping, ya limpios."""
    api_path = DATA_PATH.with_name("openlibrary_marketing.parquet")
    web_path = DATA_PATH.with_name("books_toscrape.parquet")
    if not api_path.exists() or not web_path.exists():
        st.info("Ejecuta la ingesta de todas las fuentes y luego: python -m bookpipe.transform")
        return
    api, web = load_data(api_path), load_data(web_path)

    st.subheader("Open Library (API): libros de marketing")
    col1, col2 = st.columns(2)
    col1.metric("Libros", f"{len(api):,}")
    col2.metric("Ediciones registradas", f"{int(api['edition_count'].sum()):,}")
    decada = (api["first_publish_year"].dropna() // 10 * 10).astype(int).astype(str)
    libros = decada.value_counts().sort_index().rename_axis("decada").reset_index(name="libros")
    bars(libros, "decada", "libros", "Libros", ",.0f",
         [alt.Tooltip("decada:N", title="Década"), alt.Tooltip("libros:Q", title="Libros")],
         titulo_cat="Década de primera publicación")
    show_insight(insights.library_insight(api))
    with st.expander("Ver los 10 libros con más ediciones"):
        st.dataframe(api[["title", "author", "first_publish_year", "edition_count"]]
                     .sort_values("edition_count", ascending=False).head(10)
                     .rename(columns={"title": "Título", "author": "Autor", "first_publish_year": "Primera publicación",
                                      "edition_count": "Ediciones"}), width="stretch", hide_index=True)

    st.subheader("Books to Scrape (web scraping): catálogo de práctica")
    col1, col2 = st.columns(2)
    col1.metric("Libros", f"{len(web):,}")
    col2.metric("Precio promedio", f"GBP {web['price_gbp'].mean():.2f}")
    precio = web.groupby("rating").agg(precio=("price_gbp", "mean"), libros=("price_gbp", "size")).reset_index()
    bars(precio, "rating", "precio", "Precio promedio (GBP)", ",.2f",
         [alt.Tooltip("rating:N", title="Estrellas"), alt.Tooltip("precio:Q", title="Precio promedio", format=",.2f"),
          alt.Tooltip("libros:Q", title="Libros")], titulo_cat="Calificación (estrellas)")
    show_insight(insights.scraping_insight(web))
    st.caption("Datos de un sitio de práctica: sirven para demostrar el scraping, no son ventas reales.")


def show_upload(current: pd.DataFrame) -> None:
    """Carga de un CSV con la misma estructura del dataset de ventas."""
    st.subheader("Cargar un archivo de ventas")
    st.write("El archivo debe ser CSV, tener las mismas columnas de los ejemplos y fechas en formato mm/dd/aaaa. "
             "Se valida y se limpia con las mismas reglas del pipeline.")
    for col, (etiqueta, nombre, uso) in zip(st.columns(2), EXAMPLES):
        ruta = EXAMPLES_DIR / nombre
        if ruta.exists():
            col.download_button(etiqueta, ruta.read_bytes(), nombre, "text/csv")
            col.caption(f"{uso} Datos inventados.")
    archivo = st.file_uploader("Archivo CSV", type="csv")
    modo = st.radio("¿Qué hacer con los datos actuales?", ["Reemplazarlos", "Sumar el archivo"], horizontal=True)
    if st.button("Procesar archivo", type="primary", disabled=archivo is None):
        try:
            df, reporte = process_upload(archivo.getvalue(), archivo.name,
                                         current if modo == "Sumar el archivo" else None)
        except (SourceError, ValueError) as exc:
            st.error(f"No se cargó el archivo. {exc}")
        else:
            st.session_state["carga"] = {"df": df, "reporte": reporte, "nombre": archivo.name}
            st.rerun()

    if "carga" in st.session_state:
        carga = st.session_state["carga"]
        rep = carga["reporte"]
        st.success(f"Se cargó {carga['nombre']}: {rep['filas_salida']:,} pedidos válidos de {rep['filas_entrada']:,} filas. "
                   "Revisa la pestaña Ventas.")
        if rep.get("pedidos_repetidos_omitidos"):
            st.info(f"Pedidos repetidos que no se sumaron: {rep['pedidos_repetidos_omitidos']:,}.")
        if rep["filas_excluidas_por_nulos_clave"]:
            st.warning(f"Filas excluidas por datos faltantes o no válidos: {rep['filas_excluidas_por_nulos_clave']:,}.")
        if st.button("Volver a los datos originales"):
            del st.session_state["carga"]
            st.rerun()
    st.caption("La carga se mantiene mientras la página esté abierta y no modifica los archivos del proyecto.")


def main() -> None:
    st.set_page_config(page_title="Ventas de libros", page_icon="📚", layout="wide")
    st.title("Ventas de libros: análisis para e-commerce y marketing")
    st.markdown("<style>[data-testid='stMetricValue'] {font-size: 1.6rem;}</style>", unsafe_allow_html=True)
    carga = st.session_state.get("carga")
    st.caption(f"Fuente: {carga['nombre'] if carga else DATA_PATH.name} · pipeline bookpipe (ingesta → transformación → Data App)")

    if not DATA_PATH.exists():
        st.error("No se encontraron los datos limpios. Ejecuta: python -m bookpipe.transform")
        st.stop()
    if carga:
        df, reporte = carga["df"], carga["reporte"]
    else:
        df = load_data(DATA_PATH)
        reporte = json.loads(REPORT_PATH.read_text(encoding="utf-8")) if REPORT_PATH.exists() else {}

    # Filtros laterales.
    with st.sidebar:
        st.header("Filtros")
        fmin, fmax = df["order_date"].min().date(), df["order_date"].max().date()
        rango = st.date_input("Periodo", value=(fmin, fmax), min_value=fmin, max_value=fmax)
        cats = st.multiselect("Categoría", sorted(df["category"].unique()), default=sorted(df["category"].unique()))
        estados = st.multiselect("Estado de envío", sorted(df["ship_state"].dropna().unique()),
                                 placeholder="Todos los estados")
        tope = math.ceil(df["total_amount"].max())
        monto = st.slider(f"Monto del pedido ({currency_of(df)})", 0, tope, (0, tope))
        excluir_atipicos = st.checkbox("Excluir precios atípicos", value=False)

    start, end = (rango if isinstance(rango, tuple) and len(rango) == 2 else (fmin, fmax))
    mask = (df["order_date"].dt.date >= start) & (df["order_date"].dt.date <= end) & df["category"].isin(cats)
    mask &= df["total_amount"].between(*monto)
    if estados:
        mask &= df["ship_state"].isin(estados)
    if excluir_atipicos:
        mask &= ~df["is_price_outlier"]
    view = df[mask]

    ventas_tab, catalogos_tab, carga_tab = st.tabs(["Ventas", "Catálogos externos", "Cargar datos"])
    with carga_tab:
        show_upload(df)
    with catalogos_tab:
        show_catalogs()
    with ventas_tab:
        filtros = (start, end, tuple(cats), tuple(estados), monto, excluir_atipicos,
                   carga["nombre"] if carga else None, len(df))
        show_sales(view, reporte, filtros)


@st.fragment
def show_table(view: pd.DataFrame, filtros: tuple) -> None:
    """Tabla paginada: ordena todos los pedidos y solo envía al navegador la página elegida."""
    col1, col2 = st.columns([1, 2], vertical_alignment="bottom")
    columna = col1.selectbox("Ordenar por", list(TABLE_COLUMNS), index=1, format_func=TABLE_COLUMNS.get)
    sentido = col2.radio("Orden", ["Ascendente", "Descendente"], horizontal=True)
    if st.session_state.get("vista_tabla") != (filtros, columna, sentido):  # al cambiar algo vuelve al inicio
        st.session_state["vista_tabla"] = (filtros, columna, sentido)
        st.session_state.pop("pagina", None)  # la paginación vuelve a su valor inicial (página 1)
    view = view.sort_values(columna, ascending=sentido == "Ascendente", kind="stable",
                            key=lambda s: s if s.dtype.kind in "iufM" else s.str.lower())

    tabla = st.container()
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        texto = st.empty()
        pagina = st.pagination(math.ceil(len(view) / PAGE_SIZE), key="pagina", max_visible_pages=9)
    inicio = (pagina - 1) * PAGE_SIZE
    filas = view.iloc[inicio:inicio + PAGE_SIZE][list(TABLE_COLUMNS)]
    filas["order_date"] = filas["order_date"].dt.strftime("%d/%m/%Y")
    for col in ("item_price", "total_amount", "profit_inr"):
        filas[col] = filas[col].map("{:,.2f}".format)
    for col in ("product_name", "author"):  # evita que un símbolo del título se lea como formato
        filas[col] = filas[col].str.replace(r"([\\`*_\[\]$~:#<>])", r"\\\1", regex=True)
    tabla.table(filas.rename(columns=TABLE_COLUMNS), height=420, hide_index=True)
    texto.caption(f"Pedidos {inicio + 1:,} a {inicio + len(filas):,} de {len(view):,}")


def show_trend(view: pd.DataFrame, moneda: str) -> None:
    st.header("Tendencia de ingresos", divider="gray")
    left, right = st.columns(2)
    with left:
        st.subheader("Ingreso mensual")
        mensual = insights.monthly_revenue(view).rename_axis("mes").reset_index(name="ingreso")
        mensual["nombre"] = mensual["mes"].map(insights.month_name)
        base = alt.Chart(mensual).encode(
            x=alt.X("mes:T", axis=alt.Axis(format="%m/%Y", title=None, tickCount=6, labelAngle=0, grid=False)),
            y=alt.Y("ingreso:Q", axis=alt.Axis(format="~s", title=f"Ingreso ({moneda})", tickCount=4)),
            tooltip=[alt.Tooltip("nombre:N", title="Mes"), alt.Tooltip("ingreso:Q", title="Ingreso", format=",.0f")])
        # Los puntos transparentes amplían la zona donde aparece el detalle.
        grafico = base.mark_line(color=COLOR, strokeWidth=2) + base.mark_circle(color=COLOR, size=50) + \
            base.mark_circle(size=500, opacity=0)
        st.altair_chart(grafico.properties(height=300), width="stretch")
    with right:
        st.subheader("Ingreso por trimestre")
        trimestral = view.groupby("quarter").agg(ingreso=("total_amount", "sum"), pedidos=("id", "count")).reset_index()
        trimestral["etiqueta"] = trimestral["quarter"].str[5:] + " " + trimestral["quarter"].str[2:4]
        bars(trimestral, "etiqueta", "ingreso", f"Ingreso ({moneda})", ".3~s",
             [alt.Tooltip("quarter:N", title="Trimestre"), alt.Tooltip("ingreso:Q", title="Ingreso", format=",.0f"),
              alt.Tooltip("pedidos:Q", title="Pedidos", format=",")])
    show_insight(insights.trend_insight(view, moneda))


def show_books(view: pd.DataFrame, moneda: str) -> None:
    st.header("Libros", divider="gray")
    st.subheader("Top 10 libros por ingreso")
    top = (view.groupby("product_name")
           .agg(ingreso=("total_amount", "sum"), unidades=("quantity", "sum"), pedidos=("id", "count"))
           .sort_values("ingreso", ascending=False).head(10).reset_index())
    bars(top, "product_name", "ingreso", f"Ingreso ({moneda})", ",.0f",
         [alt.Tooltip("product_name:N", title="Título"), alt.Tooltip("ingreso:Q", title="Ingreso", format=",.0f"),
          alt.Tooltip("unidades:Q", title="Unidades"), alt.Tooltip("pedidos:Q", title="Pedidos")],
         horizontal=True, height=60 + 32 * len(top))
    show_insight(insights.books_insight(view))
    with st.expander("Ver unidades y pedidos del top 10"):
        st.dataframe(top.round(0).rename(columns={"product_name": "Título", "ingreso": "Ingreso", "unidades": "Unidades",
                                                  "pedidos": "Pedidos"}), width="stretch", hide_index=True)


def show_categories(view: pd.DataFrame, moneda: str) -> None:
    st.header("Categorías", divider="gray")
    res = insights.category_summary(view).reset_index()
    detalle = [alt.Tooltip("category:N", title="Categoría"), alt.Tooltip("ingreso:Q", title="Ingreso", format=",.0f"),
               alt.Tooltip("pedidos:Q", title="Pedidos", format=","), alt.Tooltip("margen:Q", title="Margen (%)", format=".1f")]
    left, right = st.columns(2)
    with left:
        st.subheader("Ingreso por categoría")
        bars(res, "category", "ingreso", f"Ingreso ({moneda})", ",.0f", detalle, height=260)
    with right:
        st.subheader("Margen sobre ventas por categoría")
        bars(res, "category", "margen", "Margen (%)", ".1f", detalle, height=260)
    show_insight(insights.category_insight(view))


def show_states(view: pd.DataFrame) -> None:
    st.header("Estados de envío", divider="gray")
    st.subheader("Top 10 estados por pedidos")
    top = view["ship_state"].value_counts().head(10).rename_axis("estado").reset_index(name="pedidos")
    if not top.empty:
        top["estado"] = top["estado"].str.title()
        top["parte"] = top["pedidos"] / len(view)
        bars(top, "estado", "pedidos", "Pedidos", ",.0f",
             [alt.Tooltip("estado:N", title="Estado"), alt.Tooltip("pedidos:Q", title="Pedidos", format=","),
              alt.Tooltip("parte:Q", title="Parte del total", format=".1%")], horizontal=True, height=60 + 32 * len(top))
    show_insight(insights.states_insight(view))


def show_quality(reporte: dict) -> None:
    reglas = reporte["reglas"]
    filas = [("Filas leídas", reporte["filas_entrada"]),
             ("Duplicados exactos eliminados", reporte["duplicados_exactos_eliminados"]),
             ("Filas excluidas por datos faltantes o no válidos", reporte["filas_excluidas_por_nulos_clave"]),
             ("Formas de escribir los estados, antes de limpiar", reporte["estados_antes"]),
             ("Estados, después de limpiar", reporte["estados_despues"]),
             ("Categorías nuevas", ", ".join(reporte["categorias_nuevas"]) or "Ninguna"),
             ("Pedidos con beneficio que no cuadra", reglas["beneficio_inconsistente"]),
             ("Pedidos con costo que no cuadra", reglas["costo_inconsistente"]),
             ("Pedidos con total que no cuadra", reglas["total_inconsistente"]),
             ("Precios atípicos marcados", reporte["precios_atipicos_marcados"])]
    st.table(pd.DataFrame([(a, f"{b:,}" if isinstance(b, int) else b) for a, b in filas],
                          columns=["Control", "Resultado"]), hide_index=True)


def show_sales(view: pd.DataFrame, reporte: dict, filtros: tuple) -> None:
    if view.empty:
        st.warning("Ningún pedido cumple los filtros seleccionados.")
        return

    moneda = currency_of(view)

    # Indicadores.
    items = list(kpis(view).items())
    for start in (0, 3):  # dos filas de tres para que los valores no se corten
        for col, (label, value) in zip(st.columns(3), items[start:start + 3]):
            col.metric(label, value, border=True)

    show_trend(view, moneda)
    show_books(view, moneda)
    show_categories(view, moneda)
    show_states(view)

    with st.expander("Calidad de datos y reglas de negocio"):
        if reporte:
            show_quality(reporte)
        st.caption("Los precios atípicos se marcan y se pueden excluir con el filtro lateral.")

    with st.expander("Datos filtrados"):
        show_table(view, filtros)


main()
