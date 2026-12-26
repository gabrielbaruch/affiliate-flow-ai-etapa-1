import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.core.types import Page, PageNumber, PageSize, SearchTerm
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.content import service
from app.modules.content.claims import Issue
from app.modules.content.schemas import (
    ContentCreate,
    ContentDetail,
    ContentFields,
    ContentListItem,
    DraftRequest,
    ProviderOut,
    ReviewRequest,
    VersionCreate,
    VersionOut,
    VersionRestore,
)

router = APIRouter(tags=["content"], dependencies=[Depends(require_admin)])


def _detail(db: DbSession, content_id: uuid.UUID) -> ContentDetail:
    content, issues = service.get_content(db, content_id)
    base = ContentListItem.model_validate(content).model_dump()
    return ContentDetail(**base, current=VersionOut.model_validate(content.current), issues=issues)


@router.get("/products/{product_id}/content-options", response_model=list[ProviderOut])
def content_options(product_id: uuid.UUID, db: DbSession):
    return service.list_options(db, product_id)


@router.post("/products/{product_id}/content-drafts", response_model=list[ContentFields])
def generate_drafts(product_id: uuid.UUID, payload: DraftRequest, db: DbSession):
    """Gera variações para escolha. Nada é gravado até o usuário salvar."""
    return service.generate_drafts(db, product_id, payload)


@router.post("/content-reviews", response_model=list[Issue])
def review_content(payload: ReviewRequest, db: DbSession):
    """Aponta trechos que o cadastro do produto não sustenta."""
    return service.review_for_product(db, payload.product_id, payload)


@router.get("/contents", response_model=Page[ContentListItem])
def list_contents(
    db: DbSession,
    q: SearchTerm = None,
    product_id: uuid.UUID | None = None,
    deleted: bool = False,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = service.list_contents(
        db, q=q, product_id=product_id, deleted=deleted, page=page, page_size=page_size
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/contents", response_model=ContentDetail, status_code=status.HTTP_201_CREATED)
def create_content(payload: ContentCreate, db: DbSession, admin: CurrentAdmin):
    return _detail(db, service.create_content(db, admin, payload))


@router.get("/contents/{content_id}", response_model=ContentDetail)
def get_content(content_id: uuid.UUID, db: DbSession):
    return _detail(db, content_id)


@router.delete("/contents/{content_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_content(content_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    service.delete_content(db, admin, content_id)


@router.post("/contents/{content_id}/restore", response_model=ContentDetail)
def restore_content(content_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    service.restore_content(db, admin, content_id)
    return _detail(db, content_id)


@router.get("/contents/{content_id}/versions", response_model=list[VersionOut])
def list_versions(content_id: uuid.UUID, db: DbSession):
    return service.list_versions(db, content_id)


@router.post("/contents/{content_id}/versions", response_model=ContentDetail)
def save_version(content_id: uuid.UUID, payload: VersionCreate, db: DbSession, admin: CurrentAdmin):
    service.save_version(db, admin, content_id, payload)
    return _detail(db, content_id)


@router.post("/contents/{content_id}/versions/{number}/restore", response_model=ContentDetail)
def restore_version(
    content_id: uuid.UUID,
    number: Annotated[int, Path(ge=1, le=1_000_000)],
    payload: VersionRestore,
    db: DbSession,
    admin: CurrentAdmin,
):
    service.restore_version(db, admin, content_id, number, payload.base_version)
    return _detail(db, content_id)
