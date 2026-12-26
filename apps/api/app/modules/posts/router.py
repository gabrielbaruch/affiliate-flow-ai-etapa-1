import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse

from app.core.types import Page, PageNumber, PageSize, SearchTerm
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.posts import service
from app.modules.posts.networks import NETWORKS, Network, text_length
from app.modules.posts.package import build_package
from app.modules.posts.schemas import (
    PostCreate,
    PostDetail,
    PostListItem,
    PostStatus,
    PostUpdate,
    ReviewRequest,
)
from app.modules.video.jobs import file_available
from app.modules.video.schemas import JobOut

router = APIRouter(prefix="/post-drafts", tags=["posts"], dependencies=[Depends(require_admin)])

MAX_PER_PACKAGE = 10


def _detail(db: DbSession, post_id: uuid.UUID) -> PostDetail:
    state = service.get_state(db, post_id)
    post = state.post
    job = post.video_job
    if job:
        job.file_available = file_available(job)
    return PostDetail(
        **PostListItem.model_validate(post).model_dump(),
        caption=post.caption,
        hashtags=post.hashtags,
        content_id=post.content_id,
        link=post.link,
        video_job=JobOut.model_validate(job) if job else None,
        review_note=post.review_note,
        approved_at=post.approved_at,
        text=state.text,
        text_length=text_length(state.text),
        max_text=NETWORKS[Network(post.network)].max_text,
        issues=state.issues,
        problems=state.problems,
        warnings=state.warnings,
    )


@router.get("", response_model=Page[PostListItem])
def list_posts(
    db: DbSession,
    q: SearchTerm = None,
    network: Network | None = None,
    status: PostStatus | None = None,
    product_id: uuid.UUID | None = None,
    deleted: bool = False,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = service.list_posts(
        db,
        q=q,
        network=network,
        status=status,
        product_id=product_id,
        deleted=deleted,
        page=page,
        page_size=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("", response_model=list[PostDetail], status_code=status.HTTP_201_CREATED)
def create_posts(payload: PostCreate, db: DbSession, admin: CurrentAdmin):
    return [_detail(db, post_id) for post_id in service.create_posts(db, admin, payload)]


@router.get("/export")
def export_posts(
    db: DbSession,
    id: Annotated[list[uuid.UUID], Query(min_length=1, max_length=MAX_PER_PACKAGE)],
) -> StreamingResponse:
    """ZIP com vídeo, textos e link de cada rascunho aprovado. Nada é enviado às redes."""
    package = build_package(db, id)
    return StreamingResponse(
        package.chunks(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{package.filename}"',
            "Content-Length": str(package.size),
        },
    )


@router.get("/{post_id}", response_model=PostDetail)
def get_post(post_id: uuid.UUID, db: DbSession):
    return _detail(db, post_id)


@router.put("/{post_id}", response_model=PostDetail)
def update_post(post_id: uuid.UUID, payload: PostUpdate, db: DbSession, admin: CurrentAdmin):
    service.update_post(db, admin, post_id, payload)
    return _detail(db, post_id)


@router.post("/{post_id}/review", response_model=PostDetail)
def review_post(post_id: uuid.UUID, payload: ReviewRequest, db: DbSession, admin: CurrentAdmin):
    service.review_post(db, admin, post_id, payload)
    return _detail(db, post_id)


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(post_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    service.delete_post(db, admin, post_id)


@router.post("/{post_id}/restore", response_model=PostDetail)
def restore_post(post_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    service.restore_post(db, admin, post_id)
    return _detail(db, post_id)
