"""Orquestador de ingesta: lee configs/sources.toml, extrae cada fuente habilitada y guarda Parquet.

Uso:
    python -m bookpipe.ingest --config configs/sources.toml
    python -m bookpipe.ingest --only books_toscrape -v
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import tomllib
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bookpipe.api_source import OpenLibrarySource
from bookpipe.base import Source, SourceError
from bookpipe.cloud_source import S3CsvSource
from bookpipe.csv_source import CsvSource
from bookpipe.http_client import build_session
from bookpipe.scraper_source import BooksToScrapeSource
from bookpipe.storage import write_partitioned_parquet
from bookpipe.validation import validate_extract

log = logging.getLogger("bookpipe.ingest")


@dataclass
class RunResult:
    source: str
    status: str  # ok | failed | skipped
    rows: int = 0
    output: str | None = None
    error: str | None = None


def build_source(name: str, cfg: dict[str, Any], session: Any) -> Source:
    kind = cfg.get("type")
    if kind == "csv":
        return CsvSource(cfg["path"], name=name, sep=cfg.get("sep", ","))
    if kind == "openlibrary":
        return OpenLibrarySource(query=cfg["query"], max_pages=cfg.get("max_pages", 2), session=session)
    if kind == "books_scraper":
        return BooksToScrapeSource(
            max_pages=cfg.get("max_pages", 2),
            delay_seconds=cfg.get("delay_seconds", 1.0),
            session=session,
        )
    if kind == "s3":
        return S3CsvSource(bucket=cfg["bucket"], key=cfg["key"])
    raise ValueError(f"Tipo de fuente desconocido para '{name}': {kind!r}")


def ingest_source(name: str, cfg: dict[str, Any], session: Any, output_root: Path, batch_id: str) -> RunResult:
    try:
        source = build_source(name, cfg, session)
        df = source.extract()
        df = validate_extract(df, name, required_columns=cfg.get("required_columns", []))
    except (SourceError, KeyError, ValueError) as exc:
        log.error("Fuente %s falló: %s", name, exc)
        return RunResult(name, "failed", error=str(exc))

    now = datetime.now(timezone.utc)
    df = df.assign(_source=name, _ingested_at=now.isoformat(), _batch_id=batch_id)
    try:
        out = write_partitioned_parquet(df, output_root, name, now)
    except OSError as exc:  # p. ej. ruta demasiado larga en Windows (WinError 206)
        log.error("Fuente %s: no se pudo escribir en %s: %s", name, output_root, exc)
        return RunResult(name, "failed", rows=len(df), error=f"escritura: {exc}")
    log.info("Fuente %s: %d filas -> %s", name, len(df), out)
    return RunResult(name, "ok", rows=len(df), output=str(out))


def write_run_log(output_root: Path, batch_id: str, results: list[RunResult]) -> None:
    """Auditoría mínima: una línea JSON por ejecución en data/raw/_runs.jsonl."""
    output_root.mkdir(parents=True, exist_ok=True)
    record = {
        "batch_id": batch_id,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "results": [asdict(r) for r in results],
    }
    with (output_root / "_runs.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def run(config_path: Path, output_root: Path, only: list[str] | None = None) -> list[RunResult]:
    with config_path.open("rb") as fh:
        config = tomllib.load(fh)
    batch_id = uuid.uuid4().hex[:12]
    session = build_session()
    results: list[RunResult] = []
    for name, cfg in config.get("sources", {}).items():
        if only and name not in only:
            continue
        if not cfg.get("enabled", True):
            results.append(RunResult(name, "skipped"))
            continue
        results.append(ingest_source(name, cfg, session, output_root, batch_id))
    write_run_log(output_root, batch_id, results)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingesta automatizada de fuentes de libros y ventas")
    parser.add_argument("--config", type=Path, default=Path("configs/sources.toml"))
    parser.add_argument("--output", type=Path, default=Path("data/raw"))
    parser.add_argument("--only", nargs="*", default=None, help="Nombres de fuentes a ejecutar")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    results = run(args.config, args.output, args.only)
    print(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2))
    return 1 if any(r.status == "failed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
