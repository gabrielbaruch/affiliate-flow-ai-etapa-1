import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.core.types import Page, PageNumber, PageSize
from app.modules.auth.dependencies import DbSession, require_admin
from app.modules.history.service import Action, EntityType, list_events

router = APIRouter(prefix="/history", tags=["history"], dependencies=[Depends(require_admin)])


class ChangeEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entity_type: EntityType
    entity_id: uuid.UUID
    entity_label: str
    product_id: uuid.UUID | None
    action: Action
    changes: dict[str, dict]
    created_at: datetime


@router.get("", response_model=Page[ChangeEventOut])
def list_history(
    db: DbSession,
    product_id: uuid.UUID | None = None,
    entity_type: EntityType | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = list_events(
        db, product_id=product_id, entity_type=entity_type, page=page, page_size=page_size
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}
