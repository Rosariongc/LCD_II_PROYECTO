"""Transformación y control de calidad: Parquet crudo -> datos limpios + reporte JSON.

Reglas verificadas sobre el dataset Books Selling Records (ver Informe_Proyecto.docx):
- profit_inr = item_price * profit_percentage / 100 (sin excepciones)
- cost_price = item_price - profit_inr (sin excepciones)
- item_price es el importe del pedido: ya incluye la cantidad (precio unitario = item_price / quantity).
- total_amount = item_price + shipping_price (sin excepciones)

Uso:
    python -m bookpipe.transform
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

RAW_DIR = Path("data/raw/kaggle_books_sold")
OUT_DIR = Path("data/processed")
CLEAN_FILE = "ventas_limpias.parquet"
REPORT_FILE = "reporte_calidad.json"
CATALOG_KEYS = {"openlibrary_marketing": "ol_key", "books_toscrape": "detail_url"}

CATEGORY_MAP = {"school": "School", "college": "College", "competition": "Competition"}
STATE_MAP = {"AP": "ANDHRA PRADESH", "AS": "ASSAM", "CHATTISGARH": "CHHATTISGARH", "JH": "JHARKHAND",
             "MAHARASTRA": "MAHARASHTRA", "MP": "MADHYA PRADESH", "NEW DELHI": "DELHI",
             "PONDICHERRY": "PUDUCHERRY", "RJ": "RAJASTHAN", "TAMILNADU": "TAMIL NADU",
             "UP": "UTTAR PRADESH", "WB": "WEST BENGAL"}
NUMERIC_COLS = ["quantity", "item_price", "shipping_price", "total_amount", "profit_inr",
                "profit_percentage", "cost_price"]
KEY_COLS = ["order_date", "product_name", "item_price", "quantity", "category", "total_amount"]
META_COLS_PREFIX = "_"


def transform(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Aplica limpieza, validaciones y columnas derivadas. Devuelve (datos, reporte)."""
    report: dict[str, Any] = {"filas_entrada": int(len(raw))}
    df = raw.copy()

    # 1. Duplicados exactos (ignorando metadatos de ingesta).
    business = [c for c in df.columns if not c.startswith(META_COLS_PREFIX)]
    df = df.drop_duplicates(subset=business)
    report["duplicados_exactos_eliminados"] = report["filas_entrada"] - len(df)
    report["ids_duplicados"] = int(df["id"].duplicated().sum())

    # 2. Género: la columna 'gender' original es un indicador numérico (1 = F, 0 = M).
    #    Se verifica que coincida con la etiqueta F/M antes de conservar solo la etiqueta.
    if {"gender", "gender_f_1665_m_1815"} <= set(df.columns):
        label = df["gender_f_1665_m_1815"].astype("string").str.strip().str.upper()
        flag_matches = ((df["gender"] == 1) == (label == "F")).all()
        report["genero_flag_y_etiqueta_coinciden"] = bool(flag_matches)
        df = df.drop(columns=["gender", "gender_f_1665_m_1815"]).assign(gender=label)

    # 3. Fechas.
    df["order_date"] = pd.to_datetime(df["date"], format="%m/%d/%Y", errors="coerce")
    report["fechas_no_parseables"] = int(df["order_date"].isna().sum())
    df["year"] = df["order_date"].dt.year
    df["month"] = df["order_date"].dt.month
    df["quarter"] = df["order_date"].dt.to_period("Q").astype("string").str.replace("Q", "-T", regex=False)

    # 4. Categorías: unificar mayúsculas y espacios. Las que no están en CATEGORY_MAP se conservan.
    report["categorias_antes"] = {str(k): int(v) for k, v in df["category"].value_counts().items()}
    category = df["category"].astype("string").str.strip().str.lower().replace("", pd.NA)
    df["category"] = category.map(CATEGORY_MAP).astype("string").fillna(category.str.capitalize())
    report["categorias_nuevas"] = sorted(set(df["category"].dropna()) - set(CATEGORY_MAP.values()))

    # 5. Tipos numéricos y textos.
    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ["product_name", "author", "publication", "ship_city", "ship_state"]:
        df[col] = df[col].astype("string").str.strip()

    # Estados: unificar mayúsculas, espacios, abreviaturas y errores de escritura.
    report["estados_antes"] = int(df["ship_state"].nunique())
    df["ship_state"] = df["ship_state"].str.upper().str.replace(r"\s+", " ", regex=True).replace(STATE_MAP)
    report["estados_despues"] = int(df["ship_state"].nunique())

    # 6. Registros incompletos en columnas clave: se excluyen y se cuentan.
    missing = df[KEY_COLS].isna().any(axis=1)
    report["filas_excluidas_por_nulos_clave"] = int(missing.sum())
    df = df[~missing].copy()
    if df.empty:
        raise ValueError("Ninguna fila es válida: revisa que las fechas tengan el formato mm/dd/aaaa "
                         "y que precio, cantidad y total sean números.")
    report["rango_fechas"] = [str(df["order_date"].min().date()), str(df["order_date"].max().date())]

    # 7. Validaciones de reglas de negocio.
    price_ok = (df["profit_inr"] - df["item_price"] * df["profit_percentage"] / 100).abs() <= 0.02
    cost_ok = (df["cost_price"] - (df["item_price"] - df["profit_inr"])).abs() <= 0.02
    total_ok = (df["total_amount"] - (df["item_price"] + df["shipping_price"])).abs() <= 0.02
    report["reglas"] = {
        "beneficio_inconsistente": int((~price_ok).sum()),
        "costo_inconsistente": int((~cost_ok).sum()),
        "total_inconsistente": int((~total_ok).sum()),
    }

    # 8. Precios atípicos (regla IQR): se marcan, no se eliminan.
    q1, q3 = df["item_price"].quantile([0.25, 0.75])
    iqr = q3 - q1
    df["is_price_outlier"] = (df["item_price"] < q1 - 1.5 * iqr) | (df["item_price"] > q3 + 1.5 * iqr)
    report["precios_atipicos_marcados"] = int(df["is_price_outlier"].sum())

    # 9. Columnas derivadas de negocio.
    df["gross_sales"] = df["item_price"]
    df["unit_price"] = df["item_price"] / df["quantity"]
    df["profit_margin_pct"] = np.where(df["gross_sales"] > 0,
                                       df["profit_inr"] / df["gross_sales"] * 100, np.nan)

    # customer_id es un identificador de cliente: no se usa en el análisis y no se publica (ver Anexo C del informe).
    df = df.drop(columns=["date", "time", "customer_id"], errors="ignore").sort_values("order_date").reset_index(drop=True)
    report["filas_salida"] = int(len(df))
    report["indicadores"] = {
        "ingreso_total_inr": round(float(df["total_amount"].sum()), 2),
        "pedidos": int(len(df)),
        "unidades": int(df["quantity"].sum()),
        "beneficio_inr": round(float(df["profit_inr"].sum()), 2),
    }
    return df, report


def load_raw(raw_dir: Path = RAW_DIR, all_runs: bool = False) -> pd.DataFrame:
    """Lee la última ingesta de la fuente. Con all_runs=True une todas las ingestas guardadas."""
    files = sorted(raw_dir.rglob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No hay Parquet crudo en {raw_dir}. Ejecuta primero la ingesta.")
    if not all_runs:
        files = files[-1:]
    return pd.concat((pd.read_parquet(f) for f in files), ignore_index=True)


def clean_catalog(raw: pd.DataFrame, key: str) -> pd.DataFrame:
    """Limpia un catálogo externo: textos sin espacios, sin títulos vacíos y sin claves repetidas."""
    df = raw.copy()
    df["title"] = df["title"].astype("string").str.strip()
    return df.dropna(subset=["title"]).drop_duplicates(subset=[key], keep="last").reset_index(drop=True)


def transform_catalogs(raw_root: Path, out_dir: Path) -> dict[str, int]:
    """Procesa la API y el scraping si ya se ingirieron. Devuelve las filas guardadas por fuente."""
    rows: dict[str, int] = {}
    for source, key in CATALOG_KEYS.items():
        if not (raw_root / source).exists():
            continue
        df = clean_catalog(load_raw(raw_root / source), key)
        out_dir.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out_dir / f"{source}.parquet", index=False, compression="snappy", engine="pyarrow")
        rows[source] = len(df)
    return rows


def write_outputs(df: pd.DataFrame, report: dict[str, Any], out_dir: Path = OUT_DIR) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_path = out_dir / CLEAN_FILE
    report_path = out_dir / REPORT_FILE
    df.to_parquet(clean_path, index=False, compression="snappy", engine="pyarrow")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return clean_path, report_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Transforma los datos crudos y genera el reporte de calidad")
    parser.add_argument("--raw", type=Path, default=RAW_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--acumular", action="store_true", help="Une todas las ingestas de ventas guardadas")
    args = parser.parse_args(argv)
    clean, report = transform(load_raw(args.raw, all_runs=args.acumular))
    report["catalogos"] = transform_catalogs(args.raw.parent, args.out)
    clean_path, report_path = write_outputs(clean, report, args.out)
    print(f"Datos limpios: {clean_path} ({len(clean)} filas)")
    print(f"Reporte de calidad: {report_path}")
    print(f"Catálogos externos: {report['catalogos']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
