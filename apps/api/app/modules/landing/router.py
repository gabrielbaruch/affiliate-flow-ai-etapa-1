import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import StreamingResponse

from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.landing import service
from app.modules.landing.export import build_site
from app.modules.landing.schemas import (
    ItemCreate,
    ItemOrder,
    ItemUpdate,
    LandingOut,
    LandingUpdate,
    PublicLanding,
)

router = APIRouter(prefix="/landing", tags=["landing"], dependencies=[Depends(require_admin)])
# Sem login de propósito. Devolve só o que está publicado e nunca redireciona.
public_router = APIRouter(prefix="/public/landing", tags=["public"])

ImageSize = Literal["full", "thumb"]


def _image(content: bytes, content_type: str) -> Response:
    return Response(
        content,
        media_type=content_type,
        headers={"Content-Security-Policy": "default-src 'none'; sandbox"},
    )


@router.get("", response_model=LandingOut)
def get_landing(db: DbSession):
    return service.get_landing(db)


@router.put("", response_model=LandingOut)
def update_landing(payload: LandingUpdate, db: DbSession, admin: CurrentAdmin):
    service.update_landing(db, admin, payload)
    return service.get_landing(db)


@router.get("/preview", response_model=PublicLanding)
def preview_landing(db: DbSession):
    return service.public_landing(db, preview=True)


@router.get("/preview/items/{item_id}/image")
def preview_image(item_id: uuid.UUID, db: DbSession, size: ImageSize = "thumb") -> Response:
    return _image(*service.public_image(db, item_id, thumbnail=size == "thumb", preview=True))


@router.get("/site")
def export_site(db: DbSession) -> StreamingResponse:
    """ZIP com a página pronta para uma hospedagem de arquivos. Nada é enviado a ninguém."""
    return build_site(db).response()


@router.post("/items", response_model=LandingOut, status_code=status.HTTP_201_CREATED)
def add_item(payload: ItemCreate, db: DbSession, admin: CurrentAdmin):
    service.add_item(db, admin, payload.product_id)
    return service.get_landing(db)


@router.put("/items/order", response_model=LandingOut)
def reorder(payload: ItemOrder, db: DbSession):
    service.reorder(db, payload.ids)
    return service.get_landing(db)


@router.put("/items/{item_id}", response_model=LandingOut)
def update_item(item_id: uuid.UUID, payload: ItemUpdate, db: DbSession, admin: CurrentAdmin):
    service.update_item(db, admin, item_id, payload)
    return service.get_landing(db)


@router.delete("/items/{item_id}", response_model=LandingOut)
def remove_item(item_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    service.remove_item(db, admin, item_id)
    return service.get_landing(db)


@public_router.get("", response_model=PublicLanding)
def public_landing(db: DbSession):
    return service.public_landing(db)


@public_router.get("/items/{item_id}/image")
def public_image(item_id: uuid.UUID, db: DbSession, size: ImageSize = "thumb") -> Response:
    return _image(*service.public_image(db, item_id, thumbnail=size == "thumb"))
