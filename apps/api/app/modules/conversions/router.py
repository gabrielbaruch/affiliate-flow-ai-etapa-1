import uuid

from fastapi import APIRouter, Depends, status

from app.core.types import Page, PageNumber, PageSize
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.conversions import service
from app.modules.conversions.assistants import ASSISTANTS
from app.modules.conversions.schemas import (
    AssistantOut,
    ConversionComplete,
    ConversionCreate,
    ConversionOut,
    ConversionStatus,
    MatchRequest,
    MatchResult,
)
from app.modules.platforms.rules import Platform

router = APIRouter(
    prefix="/conversions", tags=["conversions"], dependencies=[Depends(require_admin)]
)


@router.get("/assistants", response_model=list[AssistantOut])
def list_assistants():
    return list(ASSISTANTS.values())


@router.post("", response_model=list[ConversionOut], status_code=status.HTTP_201_CREATED)
def open_conversions(payload: ConversionCreate, db: DbSession):
    return service.open_conversions(db, payload.product_ids)


@router.get("", response_model=Page[ConversionOut])
def list_conversions(
    db: DbSession,
    status: ConversionStatus | None = None,
    platform: Platform | None = None,
    product_id: uuid.UUID | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = service.list_conversions(
        db,
        status=status,
        platform=platform,
        product_id=product_id,
        page=page,
        page_size=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/match", response_model=MatchResult)
def match_links(payload: MatchRequest, db: DbSession):
    """Sugere a qual produto pertence cada link colado. Nada é gravado."""
    return service.match_links(db, payload)


@router.post("/complete", response_model=list[ConversionOut])
def complete(payload: ConversionComplete, db: DbSession, admin: CurrentAdmin):
    return service.complete(db, admin, payload)


@router.post("/{conversion_id}/cancel", response_model=ConversionOut)
def cancel(conversion_id: uuid.UUID, db: DbSession):
    return service.cancel(db, conversion_id)
