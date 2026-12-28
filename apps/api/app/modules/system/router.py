import logging

from fastapi import APIRouter, Depends

from app.modules.auth.dependencies import require_admin
from app.modules.health.service import readiness
from app.modules.publishing.base import is_alive
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/system", tags=["system"], dependencies=[Depends(require_admin)])


def _check_worker() -> str:
    # limit=1: volta na primeira resposta, em vez de esperar o prazo inteiro.
    try:
        return "ok" if celery_app.control.ping(timeout=1.0, limit=1) else "error"
    except Exception as exc:
        logger.error("health_falhou item=worker tipo=%s", type(exc).__name__)
        return "error"


@router.get("/status")
def system_status() -> dict[str, dict[str, str]]:
    """Visão completa para o painel, incluindo o worker. Exige login."""
    publisher = "ok" if is_alive() else "error"
    return {"checks": {**readiness(), "worker": _check_worker(), "publisher": publisher}}
