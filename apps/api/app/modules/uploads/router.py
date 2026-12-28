import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, status
from fastapi.responses import FileResponse

from app.core.types import Page, PageNumber, PageSize
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.uploads import service
from app.modules.uploads.models import UploadedVideo
from app.modules.uploads.schemas import (
    Description,
    DescriptionRequest,
    PrepareRequest,
    ProductChoice,
    UploadCreate,
    UploadOut,
)

router = APIRouter(prefix="/uploads", tags=["uploads"], dependencies=[Depends(require_admin)])


def _out(db: DbSession, upload: UploadedVideo) -> dict:
    return service.describe(db, [upload])[0]


@router.get("", response_model=Page[UploadOut])
def list_uploads(db: DbSession, page: PageNumber = 1, page_size: PageSize = 20):
    items, total = service.list_uploads(db, page=page, page_size=page_size)
    return {
        "items": service.describe(db, items),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", response_model=UploadOut, status_code=status.HTTP_201_CREATED)
def start_upload(payload: UploadCreate, db: DbSession, admin: CurrentAdmin):
    """Abre o envio, ou devolve o que ficou pela metade. As partes vão em /parts."""
    return _out(db, service.start(db, admin, payload))


@router.get("/{upload_id}", response_model=UploadOut)
def get_upload(upload_id: uuid.UUID, db: DbSession):
    return _out(db, service.get_upload(db, upload_id))


@router.put("/{upload_id}/parts", response_model=UploadOut)
def add_part(
    upload_id: uuid.UUID,
    db: DbSession,
    offset: Annotated[int, Query(ge=0)],
    content: Annotated[bytes, Body(media_type="application/octet-stream")],
):
    """received_bytes na resposta diz de onde continuar."""
    return _out(db, service.add_part(db, upload_id, offset, content))


@router.post("/{upload_id}/complete", response_model=UploadOut)
def complete_upload(upload_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return _out(db, service.complete(db, admin, upload_id))


@router.post("/{upload_id}/retry", response_model=UploadOut)
def retry_upload(upload_id: uuid.UUID, db: DbSession):
    return _out(db, service.retry(db, upload_id))


@router.put("/{upload_id}/product", response_model=UploadOut)
def choose_product(
    upload_id: uuid.UUID, payload: ProductChoice, db: DbSession, admin: CurrentAdmin
):
    return _out(db, service.choose_product(db, admin, upload_id, payload.product_id))


@router.post("/{upload_id}/description", response_model=Description)
def write_description(upload_id: uuid.UUID, payload: DescriptionRequest, db: DbSession):
    caption, hashtags = service.write_description(db, upload_id, payload)
    return {"caption": caption, "hashtags": hashtags}


@router.post("/{upload_id}/posts", response_model=UploadOut, status_code=status.HTTP_201_CREATED)
def prepare_posts(
    upload_id: uuid.UUID, payload: PrepareRequest, db: DbSession, admin: CurrentAdmin
):
    """Cria os rascunhos para revisão. Não publica."""
    service.prepare_posts(db, admin, upload_id, payload)
    return _out(db, service.get_upload(db, upload_id))


@router.get("/{upload_id}/file")
def upload_file(upload_id: uuid.UUID, db: DbSession, download: bool = False) -> FileResponse:
    return FileResponse(
        service.file_path(db, upload_id),
        media_type="video/mp4",
        filename=f"video-{upload_id.hex[:8]}.mp4",
        content_disposition_type="attachment" if download else "inline",
        headers={"Content-Security-Policy": "default-src 'none'; sandbox"},
    )


@router.delete("/{upload_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_upload(upload_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    service.delete(db, admin, upload_id)
