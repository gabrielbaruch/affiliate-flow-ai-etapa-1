import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.types import Page, PageNumber, PageSize, SearchTerm
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.platforms.rules import Platform
from app.modules.products import service
from app.modules.products.models import Product
from app.modules.products.schemas import (
    ProductCreate,
    ProductOut,
    ProductSort,
    ProductUpdate,
)

router = APIRouter(tags=["products"], dependencies=[Depends(require_admin)])

PriceFilter = Annotated[Decimal | None, Query(ge=0, le=Decimal("9999999.99"))]


def _out(product: Product, similar: Sequence[Product] = ()) -> ProductOut:
    computed = {
        "score": service.score_of(product),
        "pending": service.pending_fields(product),
        "similar": similar,
    }
    return ProductOut.model_validate(
        {f: getattr(product, f) for f in ProductOut.model_fields if f not in computed} | computed,
        from_attributes=True,
    )


@router.get("/products", response_model=Page[ProductOut])
def list_products(
    db: DbSession,
    q: SearchTerm = None,
    platform: Platform | None = None,
    category_id: uuid.UUID | None = None,
    min_price: PriceFilter = None,
    max_price: PriceFilter = None,
    min_commission: Annotated[Decimal | None, Query(ge=0, le=100)] = None,
    has_link: bool | None = None,
    deleted: bool = False,
    sort: ProductSort = ProductSort.RECENT,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    filters = service.ProductFilters(
        q=q,
        platform=platform,
        category_id=category_id,
        min_price=min_price,
        max_price=max_price,
        min_commission=min_commission,
        has_link=has_link,
        deleted=deleted,
    )
    products, total = service.list_products(db, filters, sort, page, page_size)
    return {
        "items": [_out(product) for product in products],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, db: DbSession, admin: CurrentAdmin):
    return _out(service.create_product(db, admin, payload))


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: uuid.UUID, db: DbSession):
    product = service.get_product(db, product_id)
    return _out(product, service.similar_products(db, product))


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: uuid.UUID, payload: ProductUpdate, db: DbSession, admin: CurrentAdmin
):
    return _out(service.update_product(db, admin, product_id, payload))


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    """Exclusão lógica: o registro continua no banco e pode ser restaurado."""
    service.delete_product(db, admin, product_id)


@router.post("/products/{product_id}/restore", response_model=ProductOut)
def restore_product(product_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return _out(service.restore_product(db, admin, product_id))


@router.post("/products/{product_id}/confirm-values", response_model=ProductOut)
def confirm_values(product_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return _out(service.confirm_values(db, admin, product_id))
