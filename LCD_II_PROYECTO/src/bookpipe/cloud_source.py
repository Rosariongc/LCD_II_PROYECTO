"""Fuente cloud: CSV almacenado en Amazon S3 (requiere `pip install boto3` y credenciales AWS)."""

from __future__ import annotations

import io
from typing import Any

import pandas as pd

from bookpipe.base import Source, SourceError


class S3CsvSource(Source):
    name = "cloud_s3"

    def __init__(self, bucket: str, key: str, client: Any | None = None):
        self.bucket = bucket
        self.key = key
        self._client = client  # inyectable: permite probar sin AWS real

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import boto3
            except ImportError as exc:
                raise SourceError("Falta boto3. Instálalo con: pip install boto3") from exc
            self._client = boto3.client("s3")
        return self._client

    def extract(self) -> pd.DataFrame:
        try:
            obj = self._get_client().get_object(Bucket=self.bucket, Key=self.key)
            body = obj["Body"].read()
        except SourceError:
            raise
        except Exception as exc:  # botocore lanza múltiples subclases; se unifica el error
            raise SourceError(f"No se pudo leer s3://{self.bucket}/{self.key}: {exc}") from exc
        try:
            df = pd.read_csv(io.BytesIO(body))
        except pd.errors.ParserError as exc:
            raise SourceError(f"CSV mal formado en s3://{self.bucket}/{self.key}: {exc}") from exc
        return self.normalize(df)
