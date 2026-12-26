import uuid

from fastapi import APIRouter, Depends, status

from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.categories import service
from app.modules.categories.schemas import CategoryIn, CategoryListItem, CategoryOut

router = APIRouter(prefix="/categories", tags=["categories"], dependencies=[Depends(require_admin)])


@router.get("", response_model=list[CategoryListItem])
def list_categories(db: DbSession):
    return service.list_categories(db)


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryIn, db: DbSession, admin: CurrentAdmin):
    return service.create_category(db, admin, payload.name)


@router.patch("/{category_id}", response_model=CategoryOut)
def rename_category(
    category_id: uuid.UUID, payload: CategoryIn, db: DbSession, admin: CurrentAdmin
):
    return service.rename_category(db, admin, category_id, payload.name)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    service.delete_category(db, admin, category_id)
