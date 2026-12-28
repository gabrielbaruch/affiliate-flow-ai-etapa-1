import uuid

from fastapi import APIRouter, Depends, Response, status

from app.modules.ads import service
from app.modules.ads.schemas import (
    AdRequest,
    AdStart,
    AdStarted,
    AdText,
    Analysis,
    MontageCreated,
    MontageRequest,
)
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin

router = APIRouter(tags=["ads"], dependencies=[Depends(require_admin)])


@router.post("/ads/start", response_model=AdStarted, status_code=status.HTTP_201_CREATED)
def start(payload: AdStart, response: Response, db: DbSession, admin: CurrentAdmin):
    """Cadastra pelo link ou devolve o produto que já existia (200)."""
    product, created = service.start(db, admin, payload)
    if not created:
        response.status_code = status.HTTP_200_OK
    return AdStarted(product_id=product.id, name=product.name, created=created)


@router.get("/products/{product_id}/analysis", response_model=Analysis)
def analyze(product_id: uuid.UUID, db: DbSession):
    return service.analyze(db, product_id)


@router.get("/products/{product_id}/ads", response_model=list[AdText])
def list_texts(product_id: uuid.UUID, db: DbSession):
    return service.list_texts(db, product_id)


@router.post("/products/{product_id}/ads", response_model=list[AdText])
def write(product_id: uuid.UUID, payload: AdRequest, db: DbSession, admin: CurrentAdmin):
    return service.write(db, admin, product_id, payload)


@router.post(
    "/products/{product_id}/ads/montage",
    response_model=MontageCreated,
    status_code=status.HTTP_201_CREATED,
)
def montage(product_id: uuid.UUID, payload: MontageRequest, db: DbSession, admin: CurrentAdmin):
    video_id, seconds = service.montage(db, admin, product_id, payload)
    return {"video_id": video_id, "seconds": seconds}
