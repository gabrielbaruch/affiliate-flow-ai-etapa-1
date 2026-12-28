"""Registro central dos modelos: importe aqui os modelos de cada módulo novo.

O Alembic usa este arquivo para enxergar todas as tabelas, e o SQLAlchemy para
resolver os relacionamentos entre módulos.
"""

from app.core.database import Base
from app.modules.affiliate_links import models as affiliate_links_models
from app.modules.analytics import models as analytics_models
from app.modules.auth import models as auth_models
from app.modules.categories import models as categories_models
from app.modules.connections import models as connections_models
from app.modules.content import models as content_models
from app.modules.conversions import models as conversions_models
from app.modules.history import models as history_models
from app.modules.imports import models as imports_models
from app.modules.landing import models as landing_models
from app.modules.media import models as media_models
from app.modules.posts import models as posts_models
from app.modules.products import models as products_models
from app.modules.publishing import models as publishing_models
from app.modules.uploads import models as uploads_models
from app.modules.video import models as video_models

__all__ = [
    "Base",
    "affiliate_links_models",
    "analytics_models",
    "auth_models",
    "categories_models",
    "connections_models",
    "content_models",
    "conversions_models",
    "history_models",
    "imports_models",
    "landing_models",
    "media_models",
    "posts_models",
    "products_models",
    "publishing_models",
    "uploads_models",
    "video_models",
]
