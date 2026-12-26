import uuid

from fastapi import APIRouter, Depends, status

from app.core.types import Page, PageNumber, PageSize, SearchTerm
from app.modules.affiliate_links import service
from app.modules.affiliate_links.schemas import (
    AffiliateLinkCreate,
    AffiliateLinkListItem,
    AffiliateLinkOut,
    AffiliateLinkUpdate,
)
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.platforms.rules import Platform

router = APIRouter(tags=["affiliate-links"], dependencies=[Depends(require_admin)])


@router.get("/affiliate-links", response_model=Page[AffiliateLinkListItem])
def list_links(
    db: DbSession,
    q: SearchTerm = None,
    platform: Platform | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = service.list_links(db, q=q, platform=platform, page=page, page_size=page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post(
    "/products/{product_id}/affiliate-links",
    response_model=AffiliateLinkOut,
    status_code=status.HTTP_201_CREATED,
)
def create_link(
    product_id: uuid.UUID, payload: AffiliateLinkCreate, db: DbSession, admin: CurrentAdmin
):
    """Cadastra um link já gerado pelo usuário no programa oficial. O sistema não gera links."""
    return service.create_link(db, admin, product_id, payload)


@router.patch("/affiliate-links/{link_id}", response_model=AffiliateLinkOut)
def update_link(
    link_id: uuid.UUID, payload: AffiliateLinkUpdate, db: DbSession, admin: CurrentAdmin
):
    return service.update_link(db, admin, link_id, payload)


@router.delete("/affiliate-links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(link_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    service.delete_link(db, admin, link_id)
