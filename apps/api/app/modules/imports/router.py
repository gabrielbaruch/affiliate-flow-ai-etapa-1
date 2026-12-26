import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, UploadFile, status

from app.core.csv_http import csv_response, read_upload
from app.core.errors import FieldError
from app.core.types import Page, PageNumber, PageSize
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.imports import reader, service
from app.modules.imports.schemas import (
    BatchOut,
    ImportPreview,
    ItemComplete,
    ItemOut,
    ItemStatus,
    ItemUpdate,
    ReadyComplete,
    ReadyResult,
)

router = APIRouter(prefix="/imports", tags=["imports"], dependencies=[Depends(require_admin)])


def _checked(
    db: DbSession,
    file: UploadFile | None = None,
    text: Annotated[str | None, Form()] = None,
) -> tuple[str, ImportPreview]:
    """Lê o arquivo ou os endereços colados. Nada é gravado nem acessado."""
    if (file is None) == (text is None):
        raise FieldError("file", "Envie um arquivo ou cole os endereços.")
    if file:
        name, raw = read_upload(file)
        return "csv", service.preview(db, name, raw, lambda: reader.table_from_csv(raw))
    raw = text.encode("utf-8", "replace")
    preview = service.preview(db, "Links colados", raw, lambda: reader.table_from_text(text))
    return "urls", preview


Checked = Annotated[tuple[str, ImportPreview], Depends(_checked)]


@router.get("/template")
def template():
    return csv_response(service.template(), "modelo-produtos.csv")


@router.post("/preview", response_model=ImportPreview)
def preview_import(checked: Checked):
    return checked[1]


@router.post("", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
def confirm_import(
    checked: Checked,
    digest: Annotated[str, Form(pattern=r"^[0-9a-f]{64}$")],
    db: DbSession,
    admin: CurrentAdmin,
    accept_partial: Annotated[bool, Form()] = False,
):
    """Grava na fila as linhas novas, com o mesmo conteúdo e o `digest` da prévia."""
    source, preview = checked
    return service.confirm(db, admin, source, preview, digest, accept_partial)


@router.get("", response_model=Page[BatchOut])
def list_batches(db: DbSession, page: PageNumber = 1, page_size: PageSize = 20):
    items, total = service.list_batches(db, page, page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/{batch_id}/undo", response_model=BatchOut)
def undo_import(batch_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return service.undo(db, admin, batch_id)


@router.get("/items", response_model=Page[ItemOut])
def list_items(
    db: DbSession,
    status: ItemStatus | None = None,
    batch_id: uuid.UUID | None = None,
    ready: bool = False,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = service.list_items(
        db, status=status, batch_id=batch_id, ready=ready, page=page, page_size=page_size
    )
    return {
        "items": [service.item_out(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/items/complete-ready", response_model=ReadyResult)
def complete_ready(payload: ReadyComplete, db: DbSession, admin: CurrentAdmin):
    return service.complete_ready(db, admin, payload.official_confirmed)


@router.get("/items/{item_id}", response_model=ItemOut)
def get_item(item_id: uuid.UUID, db: DbSession):
    return service.item_out(service.get_item(db, item_id))


@router.patch("/items/{item_id}", response_model=ItemOut)
def update_item(item_id: uuid.UUID, payload: ItemUpdate, db: DbSession):
    return service.item_out(service.update_item(db, item_id, payload))


@router.post("/items/{item_id}/complete", response_model=ItemOut)
def complete_item(item_id: uuid.UUID, payload: ItemComplete, db: DbSession, admin: CurrentAdmin):
    return service.item_out(service.complete_item(db, admin, item_id, payload))


@router.post("/items/{item_id}/discard", response_model=ItemOut)
def discard_item(item_id: uuid.UUID, db: DbSession):
    """Tira da fila sem apagar. Pode ser reaberto."""
    return service.item_out(service.discard_item(db, item_id))


@router.post("/items/{item_id}/reopen", response_model=ItemOut)
def reopen_item(item_id: uuid.UUID, db: DbSession):
    return service.item_out(service.reopen_item(db, item_id))
