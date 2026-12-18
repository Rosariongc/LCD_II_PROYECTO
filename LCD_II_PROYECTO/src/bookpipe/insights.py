"""Conclusiones del dashboard: se calculan con los datos filtrados, no son textos fijos."""

from __future__ import annotations

import pandas as pd

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre",
         "octubre", "noviembre", "diciembre"]


def month_name(fecha: pd.Timestamp) -> str:
    return f"{MESES[fecha.month - 1]} de {fecha.year}"


def monthly_revenue(df: pd.DataFrame) -> pd.Series:
    """Ingreso por mes; los meses sin ventas cuentan como cero."""
    return df.groupby(df["order_date"].dt.to_period("M").dt.to_timestamp())["total_amount"].sum().asfreq("MS", fill_value=0)


def category_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Ingreso, pedidos y margen sobre ventas (%) por categoría, de mayor a menor ingreso."""
    res = df.groupby("category").agg(ingreso=("total_amount", "sum"), pedidos=("id", "count"),
                                     ventas=("gross_sales", "sum"), beneficio=("profit_inr", "sum"))
    res["margen"] = res["beneficio"] / res["ventas"] * 100
    return res.sort_values("ingreso", ascending=False)


def trend_insight(df: pd.DataFrame, moneda: str) -> str:
    mensual = monthly_revenue(df)
    total = mensual.sum()
    if len(mensual) == 1 or not total:
        return f"Los pedidos seleccionados son de un solo mes: {month_name(mensual.index[0])}."
    mejor, peor = mensual.idxmax(), mensual.idxmin()
    texto = (f"El mes de mayor ingreso fue {month_name(mejor)}, con {moneda} {mensual[mejor]:,.0f} "
             f"({mensual[mejor] / total * 100:.1f} % del total). El más bajo fue {month_name(peor)}, "
             f"con {moneda} {mensual[peor]:,.0f}.")
    ultimo = mensual.index[-1].year
    actual, anterior = mensual[mensual.index.year == ultimo], mensual[mensual.index.year == ultimo - 1]
    if len(actual) == len(anterior) == 12 and anterior.sum():
        razon = actual.sum() / anterior.sum()
        if razon >= 2:
            texto += f" El ingreso de {ultimo} fue {razon:.1f} veces el de {ultimo - 1}."
        else:
            texto += f" En {ultimo} el ingreso fue {abs(razon - 1) * 100:.1f} % {'mayor' if razon >= 1 else 'menor'} que en {ultimo - 1}."
    return texto


def books_insight(df: pd.DataFrame) -> str:
    ingreso = df.groupby("product_name")["total_amount"].sum().sort_values(ascending=False)
    total = ingreso.sum()
    if len(ingreso) <= 5 or not total:
        return f"La selección tiene pocos títulos ({len(ingreso)}) para medir si las ventas están concentradas."
    cinco = ingreso.head(5).sum() / total * 100
    parejo = 5 / len(ingreso) * 100
    texto = (f"5 de los {len(ingreso):,} títulos suman el {cinco:.1f} % del ingreso, "
             f"y el primero aporta el {ingreso.iloc[0] / total * 100:.1f} %.")
    if cinco >= 2 * parejo:
        texto += " Conviene cuidar el inventario de esos títulos: si se agotan, se afecta una parte importante de las ventas."
    return texto


def category_insight(df: pd.DataFrame) -> str:
    res = category_summary(df)
    lider = res.index[0]
    if len(res) == 1:
        return f"Solo está seleccionada la categoría {lider}, con un margen de {res['margen'].iloc[0]:.1f} %."
    texto = f"{lider} genera el mayor ingreso ({res['ingreso'].iloc[0] / res['ingreso'].sum() * 100:.1f} % del total)"
    rentable = res["margen"].idxmax()
    if rentable == lider:
        return f"{texto} y también tiene el margen más alto ({res['margen'].max():.1f} %)."
    return (f"{texto}, pero su margen es de {res.loc[lider, 'margen']:.1f} %. El más alto es el de {rentable}, con "
            f"{res.loc[rentable, 'margen']:.1f} %: vender más no siempre significa ganar más por cada venta.")


def states_insight(df: pd.DataFrame) -> str:
    pedidos = df["ship_state"].value_counts()
    if pedidos.empty:
        return "Los pedidos seleccionados no indican el estado de envío."
    if len(pedidos) == 1:
        return f"Todos los pedidos seleccionados con estado registrado son de {str(pedidos.index[0]).title()} ({pedidos.iloc[0]:,})."
    primero = f"{str(pedidos.index[0]).title()} concentra el {pedidos.iloc[0] / len(df) * 100:.1f} % de los pedidos ({pedidos.iloc[0]:,})"
    if len(pedidos) <= 3:
        return f"{primero}."
    return (f"{primero}. Los tres primeros estados suman el {pedidos.head(3).sum() / len(df) * 100:.1f} %, "
            f"de un total de {len(pedidos)} con ventas.")


def library_insight(api: pd.DataFrame) -> str:
    decadas = (api["first_publish_year"].dropna() // 10 * 10).astype(int).value_counts()
    libro = api.loc[api["edition_count"].idxmax()]
    return (f"La década con más libros del catálogo es la de {decadas.index[0]} ({decadas.iloc[0]} de {len(api)}). "
            f"El libro con más ediciones es «{libro['title']}», con {int(libro['edition_count'])}.")


def scraping_insight(web: pd.DataFrame) -> str:
    precio = web.groupby("rating")["price_gbp"].mean()
    return (f"El precio promedio va de GBP {precio.min():.2f} ({precio.idxmin()} estrellas) a GBP {precio.max():.2f} "
            f"({precio.idxmax()} estrellas), sin subir junto con la calificación. Con solo {len(web)} libros no se puede "
            "afirmar que exista una relación."
            if not precio.is_monotonic_increasing else
            f"El precio promedio sube con la calificación, de GBP {precio.min():.2f} a GBP {precio.max():.2f}, "
            f"pero son solo {len(web)} libros.")