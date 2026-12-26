"""Envio e recebimento de arquivos CSV pela API."""

import re

from fastapi import Response, UploadFile

from app.core.csv_table import MAX_FILE_BYTES


def csv_response(content: str, filename: str) -> Response:
    return Response(
        content.encode(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def read_upload(file: UploadFile) -> tuple[str, bytes]:
    name = re.sub(r"[\x00-\x1f\x7f]", "", file.filename or "").strip()[-200:]
    return name or "arquivo.csv", file.file.read(MAX_FILE_BYTES + 1)
