import logging

from fastapi import APIRouter, FastAPI

from app.core import models  # noqa: F401  (registra todos os modelos)
from app.core.config import get_settings
from app.core.http import hide_login_codes, install_http_protections
from app.modules.ads.router import router as ads_router
from app.modules.affiliate_links.router import router as affiliate_links_router
from app.modules.analytics.router import router as analytics_router
from app.modules.auth.dependencies import has_valid_session
from app.modules.auth.router import router as auth_router
from app.modules.categories.router import router as categories_router
from app.modules.connections.router import callback_router as connections_callback_router
from app.modules.connections.router import router as connections_router
from app.modules.content.router import router as content_router
from app.modules.conversions.router import router as conversions_router
from app.modules.health.router import router as health_router
from app.modules.history.router import router as history_router
from app.modules.imports.router import router as imports_router
from app.modules.landing.router import public_router as public_landing_router
from app.modules.landing.router import router as landing_router
from app.modules.media.router import router as media_router
from app.modules.overview.router import router as overview_router
from app.modules.posts.router import router as posts_router
from app.modules.products.router import router as products_router
from app.modules.publishing.router import router as publishing_router
from app.modules.studio.router import router as studio_router
from app.modules.system.router import router as system_router
from app.modules.uploads.router import router as uploads_router
from app.modules.video.router import router as video_router


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    hide_login_codes()
    docs_enabled = settings.app_env != "production"
    app = FastAPI(
        title="AFFILIATE FLOW AI",
        version="0.1.0",
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    install_http_protections(app, settings, has_valid_session)

    api = APIRouter(prefix="/api/v1")
    for module_router in (
        health_router,
        auth_router,
        system_router,
        categories_router,
        products_router,
        imports_router,
        affiliate_links_router,
        conversions_router,
        media_router,
        content_router,
        ads_router,
        video_router,
        studio_router,
        uploads_router,
        posts_router,
        publishing_router,
        overview_router,
        landing_router,
        public_landing_router,
        analytics_router,
        connections_router,
        connections_callback_router,
        history_router,
    ):
        api.include_router(module_router)
    app.include_router(api)
    return app


app = create_app()
