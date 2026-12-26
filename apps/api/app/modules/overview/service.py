"""Números do painel. Cada um diz de onde veio; nenhum total mistura origens."""

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.modules.affiliate_links.models import AffiliateLink
from app.modules.analytics.models import MetricEntry
from app.modules.content.models import Content
from app.modules.imports.models import ImportItem
from app.modules.products.models import Product
from app.modules.publishing.models import Publication
from app.modules.publishing.service import ready_posts
from app.modules.video.models import Video, VideoJob


def overview(db: Session) -> dict:
    def count(query) -> int:
        return db.scalar(select(func.count()).select_from(query.subquery()))

    products = select(Product.id).where(Product.deleted_at.is_(None))
    links = (
        select(AffiliateLink.id)
        .join(Product, Product.id == AffiliateLink.product_id)
        .where(AffiliateLink.deleted_at.is_(None), Product.deleted_at.is_(None))
    )
    linked = exists().where(
        AffiliateLink.product_id == Product.id, AffiliateLink.deleted_at.is_(None)
    )
    imported = exists().where(ImportItem.product_id == Product.id, ImportItem.status == "completed")
    published = select(Publication.id).where(Publication.status == "published")
    metrics = db.execute(
        select(
            func.sum(MetricEntry.clicks),
            func.sum(MetricEntry.sales),
            func.sum(MetricEntry.commission),
        ).where(MetricEntry.deleted_at.is_(None))
    ).one()
    return {
        "system": {
            "products_imported": count(products.where(imported)),
            "links_pending": count(products.where(~linked)),
            "products_without_commission": count(
                products.where(Product.commission_percent.is_(None))
            ),
            "scripts": count(select(Content.id).where(Content.deleted_at.is_(None))),
            "videos": count(
                select(VideoJob.id)
                .join(Video, Video.id == VideoJob.video_id)
                .where(
                    VideoJob.kind == "export",
                    VideoJob.status == "succeeded",
                    Video.deleted_at.is_(None),
                )
            ),
            "videos_waiting": len(ready_posts(db)),
            "publications_failed": count(
                select(Publication.id).where(Publication.status.in_(("failed", "missed")))
            ),
            "publications_uncertain": count(
                select(Publication.id).where(Publication.status == "uncertain")
            ),
        },
        "platform": {"published": count(published.where(Publication.source == "platform"))},
        "informed": {
            "links_valid": count(links),
            "published": count(published.where(Publication.source == "admin")),
            "clicks": metrics[0],
            "sales": metrics[1],
            "commission": metrics[2],
        },
    }
