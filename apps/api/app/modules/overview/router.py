from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.modules.auth.dependencies import DbSession, require_admin
from app.modules.overview import service

router = APIRouter(prefix="/overview", tags=["overview"], dependencies=[Depends(require_admin)])


class SystemNumbers(BaseModel):
    """Contados neste sistema."""

    products_imported: int
    links_pending: int
    products_without_commission: int
    scripts: int
    videos: int
    videos_waiting: int
    publications_failed: int
    publications_uncertain: int


class PlatformNumbers(BaseModel):
    """Confirmados pela API da rede."""

    published: int


class InformedNumbers(BaseModel):
    """Informados pelo administrador. Nulo quer dizer que nada foi informado."""

    links_valid: int
    published: int
    clicks: int | None
    sales: int | None
    commission: Decimal | None


class Overview(BaseModel):
    system: SystemNumbers
    platform: PlatformNumbers
    informed: InformedNumbers


@router.get("", response_model=Overview)
def overview(db: DbSession):
    return service.overview(db)
