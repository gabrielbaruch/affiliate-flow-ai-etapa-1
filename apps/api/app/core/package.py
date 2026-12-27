"""Arquivo ZIP montado em disco e enviado em partes."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import BinaryIO

from fastapi.responses import StreamingResponse

CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class Package:
    file: BinaryIO
    size: int
    filename: str

    def chunks(self) -> Iterator[bytes]:
        with self.file as source:
            while chunk := source.read(CHUNK_BYTES):
                yield chunk

    def response(self) -> StreamingResponse:
        return StreamingResponse(
            self.chunks(),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{self.filename}"',
                "Content-Length": str(self.size),
            },
        )
