import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.modules.auth.dependencies import AppSettings, CurrentAdmin, DbSession, require_admin
from app.modules.connections import service
from app.modules.connections.schemas import (
    ConnectionOut,
    ConnectRequest,
    ConnectStarted,
    Disconnected,
    NetworkOut,
)

PREFIX = "/connections"
router = APIRouter(prefix=PREFIX, tags=["connections"], dependencies=[Depends(require_admin)])
# A volta do login vem de outro site, então o navegador não envia o cookie da sessão.
callback_router = APIRouter(prefix=PREFIX, tags=["connections"])

# A página nossa recarrega em outra: só assim o navegador volta a enviar a sessão.
RETURN_PAGE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Voltando ao painel</title>
<meta name="viewport" content="width=device-width">
<meta http-equiv="refresh" content="0;url=/conexoes"></head>
<body><p>Voltando ao painel… <a href="/conexoes">Continuar</a></p></body></html>"""


def _browser_cookie(network: str) -> str:
    return f"affiliate_oauth_{network}"


def _cookie_path(network: str) -> str:
    return f"/api/v1{PREFIX}/{network}/callback"


@router.get("", response_model=list[NetworkOut])
def list_networks(db: DbSession):
    return service.overview(db)


@router.post("/{network}/start", response_model=ConnectStarted)
def start(
    network: str,
    payload: ConnectRequest,
    response: Response,
    db: DbSession,
    admin: CurrentAdmin,
    settings: AppSettings,
):
    url, browser = service.start(db, admin, network, portfolio=payload.portfolio)
    response.set_cookie(
        _browser_cookie(network),
        browser,
        max_age=service.ATTEMPT_MINUTES * 60,
        httponly=True,
        secure=settings.cookie_secure,
        # "Lax" acompanha a volta do login; o cookie da sessão continua "Strict".
        samesite="lax",
        path=_cookie_path(network),
    )
    return {"url": url}


@callback_router.get("/{network}/callback", response_class=HTMLResponse)
def callback(
    network: str,
    request: Request,
    db: DbSession,
    state: Annotated[str, Query(max_length=500)] = "",
    code: Annotated[str | None, Query(max_length=4000)] = None,
    error: Annotated[str | None, Query(max_length=500)] = None,
):
    service.network_of(network)
    browser = request.cookies.get(_browser_cookie(network), "")
    known = service.finish(db, network, state=state, browser=browser, code=code, error=error)
    page = HTMLResponse(
        RETURN_PAGE,
        headers={"Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"},
    )
    # Uma volta antiga ou falsa não pode atrapalhar o login em andamento.
    if known:
        page.delete_cookie(_browser_cookie(network), path=_cookie_path(network))
    return page


@router.post("/{connection_id}/check", response_model=ConnectionOut)
def check(connection_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return service.connection_out(service.check(db, admin, connection_id))


@router.delete("/{connection_id}", response_model=Disconnected)
def disconnect(connection_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    return service.disconnect(db, admin, connection_id)
