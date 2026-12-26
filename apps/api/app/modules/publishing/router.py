import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.types import Page, PageNumber, PageSize
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.posts.networks import Network
from app.modules.publishing import service
from app.modules.publishing.schemas import (
    Central,
    CreatorOut,
    ManualPublication,
    PublicationCreate,
    PublicationDetail,
    PublicationOut,
    PublicationStatus,
    ReadyPost,
    Resolution,
    SettingUpdate,
)
from app.modules.publishing.tiktok import PRIVACY_LABELS

router = APIRouter(
    prefix="/publications", tags=["publishing"], dependencies=[Depends(require_admin)]
)


def _detail(db: DbSession, publication_id: uuid.UUID) -> dict:
    publication = service.get_publication(db, publication_id)
    return service.describe(db, [publication])[0] | {"events": publication.events}


@router.get("/central", response_model=Central)
def central(db: DbSession):
    return service.central(db)


@router.put("/settings/{network}", response_model=Central)
def update_setting(network: Network, payload: SettingUpdate, db: DbSession, admin: CurrentAdmin):
    service.update_setting(db, admin, network, payload)
    return service.central(db)


@router.get("/ready", response_model=list[ReadyPost])
def ready_posts(db: DbSession):
    return [
        ReadyPost.model_validate(
            {
                name: getattr(post, name)
                for name in ReadyPost.model_fields
                if name not in ("link_url", "product")
            }
            | {"link_url": post.approved_link_url, "product": post.product}
        )
        for post in service.ready_posts(db)
    ]


@router.get("/creator/{connection_id}", response_model=CreatorOut)
def creator(connection_id: uuid.UUID, db: DbSession):
    """Opções que a TikTok oferece agora para a conta. Só na publicação direta."""
    found = service.creator(db, connection_id)
    levels = {level: PRIVACY_LABELS.get(level, level) for level in found.privacy_levels}
    return vars(found) | {"privacy_levels": levels}


@router.get("", response_model=Page[PublicationOut])
def list_publications(
    db: DbSession,
    status: Annotated[list[PublicationStatus] | None, Query()] = None,
    network: Network | None = None,
    post_id: uuid.UUID | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = service.list_publications(
        db, status=status, network=network, post_id=post_id, page=page, page_size=page_size
    )
    return {
        "items": service.describe(db, items),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", response_model=PublicationDetail, status_code=status.HTTP_201_CREATED)
def create(payload: PublicationCreate, db: DbSession, admin: CurrentAdmin):
    return _detail(db, service.create(db, admin, payload))


@router.post("/manual", response_model=PublicationDetail, status_code=status.HTTP_201_CREATED)
def create_manual(payload: ManualPublication, db: DbSession, admin: CurrentAdmin):
    return _detail(db, service.create_manual(db, admin, payload))


@router.get("/{publication_id}", response_model=PublicationDetail)
def get_publication(publication_id: uuid.UUID, db: DbSession):
    return _detail(db, publication_id)


@router.post("/{publication_id}/cancel", response_model=PublicationDetail)
def cancel(publication_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    service.cancel(db, admin, publication_id)
    return _detail(db, publication_id)


@router.post("/{publication_id}/check", response_model=PublicationDetail)
def check(publication_id: uuid.UUID, db: DbSession):
    service.check_now(db, publication_id)
    return _detail(db, publication_id)


@router.post("/{publication_id}/resolve", response_model=PublicationDetail)
def resolve(publication_id: uuid.UUID, payload: Resolution, db: DbSession, admin: CurrentAdmin):
    service.resolve(db, admin, publication_id, payload)
    return _detail(db, publication_id)


@router.post("/{publication_id}/validate", response_model=PublicationDetail)
def validate(publication_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    service.validate(db, admin, publication_id)
    return _detail(db, publication_id)
