import re
import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Response, UploadFile, status

from app.core.clock import today
from app.core.types import Page, PageNumber, PageSize
from app.modules.analytics import imports, service
from app.modules.analytics.csv_format import MAX_FILE_BYTES, write_csv
from app.modules.analytics.models import MetricEntry
from app.modules.analytics.schemas import (
    EntryInput,
    EntryOut,
    ImportOut,
    ImportPreview,
    Options,
    Source,
    Summary,
)
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.platforms.rules import Platform

router = APIRouter(prefix="/analytics", tags=["analytics"], dependencies=[Depends(require_admin)])


def _filters(
    start: date | None = None,
    end: date | None = None,
    product_id: uuid.UUID | None = None,
    video_id: uuid.UUID | None = None,
    source: Source | None = None,
    platform: Platform | None = None,
) -> service.Filters:
    return service.Filters(start, end, product_id, video_id, source, platform)


FiltersDep = Annotated[service.Filters, Depends(_filters)]


def _out(entry: MetricEntry) -> EntryOut:
    entry.warnings = service.warnings_for(entry)
    return EntryOut.model_validate(entry)


def _csv(content: str, filename: str) -> Response:
    return Response(
        content.encode(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _upload(file: UploadFile) -> tuple[str, bytes]:
    name = re.sub(r"[\x00-\x1f\x7f]", "", file.filename or "").strip()[-200:]
    return name or "arquivo.csv", file.file.read(MAX_FILE_BYTES + 1)


@router.get("/summary", response_model=Summary)
def summary(db: DbSession, filters: FiltersDep):
    return service.summarize(db, filters)


@router.get("/options", response_model=Options)
def options(db: DbSession):
    return service.list_options(db)


@router.get("/export")
def export(db: DbSession, filters: FiltersDep) -> Response:
    """CSV com os registros do filtro. O arquivo pode ser importado de volta."""
    return _csv(write_csv(service.all_entries(db, filters)), f"resultados-{today():%Y-%m-%d}.csv")


@router.get("/template")
def template() -> Response:
    """Só o cabeçalho, para não misturar números de exemplo com dados reais."""
    return _csv(write_csv([]), "modelo-resultados.csv")


@router.get("/entries", response_model=Page[EntryOut])
def list_entries(
    db: DbSession,
    filters: FiltersDep,
    import_id: uuid.UUID | None = None,
    deleted: bool = False,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = service.list_entries(
        db, filters, import_id=import_id, deleted=deleted, page=page, page_size=page_size
    )
    return {
        "items": [_out(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/entries", response_model=EntryOut, status_code=status.HTTP_201_CREATED)
def create_entry(payload: EntryInput, db: DbSession, admin: CurrentAdmin):
    return _out(service.get_entry(db, service.create_entry(db, admin, payload)))


@router.get("/entries/{entry_id}", response_model=EntryOut)
def get_entry(entry_id: uuid.UUID, db: DbSession):
    return _out(service.get_entry(db, entry_id))


@router.put("/entries/{entry_id}", response_model=EntryOut)
def update_entry(entry_id: uuid.UUID, payload: EntryInput, db: DbSession, admin: CurrentAdmin):
    service.update_entry(db, admin, entry_id, payload)
    return _out(service.get_entry(db, entry_id))


@router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(entry_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    service.delete_entry(db, admin, entry_id)


@router.post("/entries/{entry_id}/restore", response_model=EntryOut)
def restore_entry(entry_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    service.restore_entry(db, admin, entry_id)
    return _out(service.get_entry(db, entry_id))


@router.post("/imports/preview", response_model=ImportPreview)
def preview_import(file: UploadFile, db: DbSession):
    """Lê e confere o arquivo. Nada é gravado."""
    return imports.preview(db, *_upload(file))


@router.post("/imports", response_model=ImportOut, status_code=status.HTTP_201_CREATED)
def confirm_import(
    file: UploadFile,
    digest: Annotated[str, Form(pattern=r"^[0-9a-f]{64}$")],
    db: DbSession,
    admin: CurrentAdmin,
    accept_partial: Annotated[bool, Form()] = False,
):
    """Grava as linhas novas, com o mesmo arquivo e o `digest` que a prévia devolveu."""
    return imports.confirm(db, admin, *_upload(file), digest, accept_partial)


@router.get("/imports", response_model=Page[ImportOut])
def list_imports(db: DbSession, page: PageNumber = 1, page_size: PageSize = 20):
    items, total = imports.list_imports(db, page, page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/imports/{import_id}/undo", response_model=ImportOut)
def undo_import(import_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return imports.undo(db, admin, import_id)
