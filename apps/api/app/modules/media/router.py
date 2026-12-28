import re
import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, Header, Response, UploadFile, status

from app.core.types import Name, Page, PageNumber, PageSize, SearchTerm
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.media import service
from app.modules.media.files import MAX_AV_BYTES, MAX_PROOF_BYTES
from app.modules.media.schemas import (
    MediaDetail,
    MediaKind,
    MediaLicense,
    MediaMetadata,
    MediaOrigin,
    MediaUpdate,
    ShortText,
    SourceUrl,
)

router = APIRouter(prefix="/media", tags=["media"], dependencies=[Depends(require_admin)])

MAX_RANGE_BYTES = 4 * 1024 * 1024


@router.get("", response_model=Page[MediaDetail])
def list_media(
    db: DbSession,
    q: SearchTerm = None,
    kind: MediaKind | None = None,
    origin: MediaOrigin | None = None,
    license: MediaLicense | None = None,
    product_id: uuid.UUID | None = None,
    deleted: bool = False,
    page: PageNumber = 1,
    page_size: PageSize = 24,
):
    items, total = service.list_media(
        db,
        q=q,
        kind=kind,
        origin=origin,
        license=license,
        product_id=product_id,
        deleted=deleted,
        page=page,
        page_size=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("", response_model=MediaDetail, status_code=status.HTTP_201_CREATED)
def create_media(
    db: DbSession,
    admin: CurrentAdmin,
    file: UploadFile,
    title: Annotated[Name, Form()],
    origin: Annotated[MediaOrigin, Form()],
    license: Annotated[MediaLicense, Form()],
    rights_confirmed: Annotated[Literal["true"], Form()],
    source_url: Annotated[SourceUrl | None, Form()] = None,
    license_note: Annotated[ShortText | None, Form()] = None,
    attribution: Annotated[ShortText | None, Form()] = None,
    license_expires_on: Annotated[date | None, Form()] = None,
    product_ids: Annotated[list[uuid.UUID] | None, Form(max_length=50)] = None,
):
    data = MediaMetadata(
        title=title,
        origin=origin,
        source_url=source_url,
        license=license,
        license_note=license_note,
        attribution=attribution,
        license_expires_on=license_expires_on,
        product_ids=product_ids or [],
    )
    return service.create_media(db, admin, file.file.read(MAX_AV_BYTES + 1), data)


@router.get("/{media_id}", response_model=MediaDetail)
def get_media(media_id: uuid.UUID, db: DbSession):
    return service.get_media(db, media_id)


@router.put("/{media_id}", response_model=MediaDetail)
def update_media(media_id: uuid.UUID, payload: MediaUpdate, db: DbSession, admin: CurrentAdmin):
    return service.update_media(db, admin, media_id, payload)


@router.delete("/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media(media_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    service.delete_media(db, admin, media_id)


@router.post("/{media_id}/restore", response_model=MediaDetail)
def restore_media(media_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return service.restore_media(db, admin, media_id)


@router.post(
    "/{media_id}/license-proofs", response_model=MediaDetail, status_code=status.HTTP_201_CREATED
)
def add_license_proof(media_id: uuid.UUID, file: UploadFile, db: DbSession, admin: CurrentAdmin):
    """Guarda o documento da licença: PDF ou imagem. Os anteriores não são apagados."""
    return service.add_proof(db, admin, media_id, file.file.read(MAX_PROOF_BYTES + 1))


@router.get("/{media_id}/license-proof")
def license_proof(media_id: uuid.UUID, db: DbSession) -> Response:
    content, content_type = service.read_proof(db, media_id)
    extension = content_type.rpartition("/")[2]
    return Response(
        content,
        media_type=content_type,
        headers={
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Content-Disposition": f'attachment; filename="comprovante-{media_id}.{extension}"',
        },
    )


@router.get("/{media_id}/file")
def media_file(
    media_id: uuid.UUID,
    db: DbSession,
    size: Literal["full", "thumb"] = "full",
    range_header: Annotated[str | None, Header(alias="range")] = None,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    headers = {"Content-Security-Policy": "default-src 'none'; sandbox"}
    # O arquivo de uma mídia nunca muda. O navegador guarda a cópia, mas pergunta sempre:
    # sem sessão, a resposta é 401 e a cópia não é usada.
    etag = f'"{media_id}-{size}"'
    fresh = {"Cache-Control": "private, no-cache", "ETag": etag}
    if if_none_match and etag in if_none_match and range_header is None:
        service.require_file(db, media_id)
        return Response(status_code=304, headers=fresh)
    if size == "thumb":
        headers |= fresh
        content = service.read_file(db, media_id, thumbnail=True)
        return Response(content, media_type="image/webp", headers=headers)

    media = service.get_media(db, media_id)
    if media.kind == "image":
        headers |= fresh
    headers["Accept-Ranges"] = "bytes"
    match = re.fullmatch(r"bytes=(\d{1,12})-(\d{1,12})?", range_header or "")
    if not match:
        content = service.read_file(db, media_id, thumbnail=False)
        return Response(content, media_type=media.content_type, headers=headers)

    start, last = int(match[1]), media.size_bytes - 1
    end = min(int(match[2]) if match[2] else last, last, start + MAX_RANGE_BYTES - 1)
    if start > end:
        headers["Content-Range"] = f"bytes */{media.size_bytes}"
        return Response(status_code=416, headers=headers)
    content = service.read_file(db, media_id, thumbnail=False, start=start, length=end - start + 1)
    headers["Content-Range"] = f"bytes {start}-{end}/{media.size_bytes}"
    return Response(content, status_code=206, media_type=media.content_type, headers=headers)
