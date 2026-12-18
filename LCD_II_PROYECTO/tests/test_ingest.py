"""Prueba end-to-end sin red: CSV local + fuente rota + fuente deshabilitada."""

from __future__ import annotations

import json

import pandas as pd

from bookpipe.ingest import run


def test_run_writes_parquet_and_logs_failures(tmp_path):
    csv = tmp_path / "landing" / "books.csv"
    csv.parent.mkdir()
    csv.write_text("Title,Units Sold\nDune,10\nEmma,4\n", encoding="utf-8")

    cfg = tmp_path / "sources.toml"
    cfg.write_text(
        f"""
[sources.ventas]
type = "csv"
path = "{csv.as_posix()}"
required_columns = ["title", "units_sold"]

[sources.roto]
type = "csv"
path = "{(tmp_path / 'no.csv').as_posix()}"

[sources.apagada]
enabled = false
type = "s3"
bucket = "b"
key = "k"
""",
        encoding="utf-8",
    )
    out = tmp_path / "raw"

    results = {r.source: r for r in run(cfg, out)}

    assert results["ventas"].status == "ok" and results["ventas"].rows == 2
    assert results["roto"].status == "failed"
    assert results["apagada"].status == "skipped"

    files = list((out / "ventas").rglob("*.parquet"))
    assert len(files) == 1
    df = pd.read_parquet(files[0])
    assert {"title", "units_sold", "_source", "_ingested_at", "_batch_id"} <= set(df.columns)

    log_lines = (out / "_runs.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(log_lines[-1])["results"][1]["status"] == "failed"


def test_run_only_filter(tmp_path):
    csv = tmp_path / "b.csv"
    csv.write_text("a\n1\n", encoding="utf-8")
    cfg = tmp_path / "s.toml"
    cfg.write_text(f'[sources.uno]\ntype = "csv"\npath = "{csv.as_posix()}"\n'
                   f'[sources.dos]\ntype = "csv"\npath = "{csv.as_posix()}"\n', encoding="utf-8")
    results = run(cfg, tmp_path / "raw", only=["dos"])
    assert [r.source for r in results] == ["dos"]
