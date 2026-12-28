"""Conversão assistida: o usuário gera o link no portal oficial e o traz de volta.

O sistema não gera links nem abre endereços. O pareamento é só uma sugestão: o que se grava
são os pares que a pessoa conferiu.
"""

import re
import uuid
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import commit_or_conflict, flush_or_conflict
from app.core.errors import ConflictError, FieldError, NotFoundError
from app.modules.affiliate_links import service as links
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.affiliate_links.schemas import AffiliateLinkCreate
from app.modules.auth.models import AdminUser
from app.modules.conversions.models import LinkConversion
from app.modules.conversions.schemas import (
    ConversionComplete,
    ConversionStatus,
    Match,
    MatchKind,
    MatchRequest,
    MatchResult,
)
from app.modules.platforms.rules import InvalidUrlError, Platform, clean_url, recognize_url
from app.modules.products.models import Product

OPEN_CONFLICT = {
    "uq_link_conversions_product_open": "Outro pedido foi aberto ao mesmo tempo. Tente de novo."
}
# Aspas, vírgula e ponto e vírgula separam as colunas de uma planilha.
URL_IN_TEXT = re.compile(r"https?://[^\s\"',;<>]+", re.IGNORECASE)


def open_conversions(db: Session, product_ids: list[uuid.UUID]) -> list[LinkConversion]:
    """Abre um pedido por produto. Quem já tem pedido aberto continua com o mesmo."""
    wanted = set(product_ids)
    # Sempre na mesma ordem, para duas chamadas não travarem uma à outra.
    products = db.scalars(
        select(Product)
        .where(Product.id.in_(wanted), Product.deleted_at.is_(None))
        .order_by(Product.id)
        .with_for_update()
    ).all()
    if len(products) != len(wanted):
        raise NotFoundError("Algum produto não foi encontrado. Recarregue a página.")
    is_open = LinkConversion.status == ConversionStatus.OPEN
    current = {
        item.product_id: item
        for item in db.scalars(
            select(LinkConversion).where(LinkConversion.product_id.in_(wanted), is_open)
        )
    }
    for product in products:
        existing = current.get(product.id)
        if existing and existing.original_url == product.product_url:
            continue
        if existing:
            # A página do produto mudou: o pedido antigo pediria o link errado.
            existing.status, existing.closed_at = ConversionStatus.CANCELLED, datetime.now(UTC)
            db.flush()
        db.add(
            LinkConversion(
                id=uuid.uuid4(),
                product_id=product.id,
                platform=product.platform,
                status=ConversionStatus.OPEN,
                original_url=product.product_url,
                external_id=product.external_id,
            )
        )
    commit_or_conflict(db, OPEN_CONFLICT)
    return list(
        db.scalars(
            select(LinkConversion)
            .where(LinkConversion.product_id.in_(wanted), is_open)
            .options(selectinload(LinkConversion.product))
            .order_by(LinkConversion.created_at, LinkConversion.id)
        )
    )


def list_conversions(
    db: Session,
    *,
    status: ConversionStatus | None,
    platform: Platform | None,
    product_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> tuple[list[LinkConversion], int]:
    query = select(LinkConversion).join(LinkConversion.product)
    if status:
        query = query.where(LinkConversion.status == status)
    if platform:
        query = query.where(LinkConversion.platform == platform)
    if product_id:
        query = query.where(LinkConversion.product_id == product_id)
    total = db.scalar(
        select(func.count()).select_from(query.with_only_columns(LinkConversion.id).subquery())
    )
    # Abertos na ordem de chegada; o histórico, do mais novo para o mais antigo.
    order = (
        LinkConversion.created_at
        if status is ConversionStatus.OPEN
        else func.coalesce(LinkConversion.closed_at, LinkConversion.created_at).desc()
    )
    # Os separados juntos têm a mesma data: entre eles, vale o nome.
    rows = db.scalars(
        query.options(selectinload(LinkConversion.product))
        .order_by(order, func.lower(Product.name), LinkConversion.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


# --- pareamento ---


def _read_line(number: int, line: str, platform: Platform) -> tuple[list[Match], str | None]:
    """Links de afiliado da linha e, se houver, o anúncio citado nela."""
    found: list[Match] = []
    products: set[str] = set()
    for raw in URL_IN_TEXT.findall(line):
        url = clean_url(raw)
        match = Match(line=number, url=url[:2048], kind=MatchKind.UNKNOWN)
        try:
            recognized = recognize_url(url)
        except InvalidUrlError as exc:
            match.kind, match.message = MatchKind.REFUSED, str(exc)
            found.append(match)
            continue
        if not recognized.is_affiliate:
            if recognized.platform is platform:
                products.add(recognized.external_id)
            continue
        if recognized.platform is not platform:
            match.kind, match.message = MatchKind.REFUSED, "O link é de outra plataforma."
        found.append(match)
    return found, products.pop() if len(products) == 1 else None


def match_links(db: Session, data: MatchRequest) -> MatchResult:
    """Sugere os pares. Não grava nada."""
    rows = {
        item.id: item
        for item in db.scalars(
            select(LinkConversion).where(
                LinkConversion.id.in_(data.conversion_ids),
                LinkConversion.status == ConversionStatus.OPEN,
                LinkConversion.platform == data.platform,
            )
        )
    }
    ordered = [rows[key] for key in dict.fromkeys(data.conversion_ids) if key in rows]
    if len(ordered) != len(set(data.conversion_ids)):
        raise ConflictError("Os pedidos mudaram. Recarregue a página.")
    by_product = {item.external_id: item.id for item in ordered}

    matches: list[Match] = []
    ignored = 0
    for number, line in enumerate(data.text.splitlines(), 1):
        found, external_id = _read_line(number, line, data.platform)
        usable = [match for match in found if match.kind is MatchKind.UNKNOWN]
        if usable:
            # Imagem ou outro endereço na mesma linha da planilha não é problema.
            found = usable
        if len(usable) == 1 and external_id:
            match = usable[0]
            if external_id in by_product:
                match.kind, match.conversion_id = MatchKind.IDENTIFIED, by_product[external_id]
            else:
                match.kind = MatchKind.REFUSED
                match.message = "O produto desta linha não está entre os pedidos abertos."
        if not found and line.strip():
            ignored += 1
        matches += found

    _refuse_known(db, matches)
    taken = Counter(m.conversion_id for m in matches if m.kind is MatchKind.IDENTIFIED)
    for match in matches:
        if match.kind is MatchKind.IDENTIFIED and taken[match.conversion_id] > 1:
            match.kind, match.conversion_id = MatchKind.UNKNOWN, None
            match.message = "Há mais de um link para o mesmo produto. Escolha qual usar."
    loose = [m for m in matches if m.kind is MatchKind.UNKNOWN and m.message is None]
    waiting = [item.id for item in ordered if item.id not in taken]
    # A ordem só vale se cada pedido tiver o seu link e nada tiver sido recusado no meio.
    refused = any(match.kind is MatchKind.REFUSED for match in matches)
    if loose and len(loose) == len(waiting) and not refused:
        for match, conversion_id in zip(loose, waiting, strict=True):
            match.conversion_id = conversion_id
            match.kind = MatchKind.ORDER if len(ordered) > 1 else MatchKind.IDENTIFIED
    else:
        for match in loose:
            match.message = "Não dá para saber o produto pela ordem. Escolha."
    return MatchResult(matches=matches, ignored_lines=ignored)


def _refuse_known(db: Session, matches: list[Match]) -> None:
    urls = {match.url for match in matches}
    known = dict(
        db.execute(
            select(AffiliateLink.url, Product.name)
            .join(AffiliateLink.product)
            .where(AffiliateLink.url.in_(urls), AffiliateLink.deleted_at.is_(None))
        ).all()
    )
    seen: set[str] = set()
    for match in matches:
        if match.kind is MatchKind.REFUSED:
            continue
        if match.url in known:
            message = f"Este link já está cadastrado em: {known[match.url][:80]}."
        elif match.url in seen:
            message = "Link repetido na lista."
        else:
            seen.add(match.url)
            continue
        match.kind, match.conversion_id, match.message = MatchKind.REFUSED, None, message


# --- gravação ---


def complete(db: Session, actor: AdminUser, data: ConversionComplete) -> list[LinkConversion]:
    """Grava todos os pares ou nenhum."""
    urls = {pair.conversion_id: pair.url for pair in data.pairs}
    if len(urls) != len(data.pairs) or len(set(urls.values())) != len(data.pairs):
        raise FieldError("pairs", "Há produto ou link repetido. Cada link vale para um produto.")
    # Trava os produtos primeiro, na mesma ordem das demais operações.
    products = {
        product.id: product
        for product in db.scalars(
            select(Product)
            .where(
                Product.id.in_(
                    select(LinkConversion.product_id).where(LinkConversion.id.in_(urls))
                ),
                Product.deleted_at.is_(None),
            )
            .order_by(Product.id)
            .with_for_update()
        )
    }
    conversions = db.scalars(
        select(LinkConversion)
        .where(LinkConversion.id.in_(urls), LinkConversion.status == ConversionStatus.OPEN)
        .options(selectinload(LinkConversion.product))
        .order_by(LinkConversion.id)
        .with_for_update()
    ).all()
    if len(conversions) != len(urls):
        raise ConflictError("Algum pedido já foi concluído ou cancelado. Recarregue a página.")
    now = datetime.now(UTC)
    for conversion in conversions:
        product = products.get(conversion.product_id)
        if product is None:
            raise ConflictError(
                f"O produto foi excluído: {conversion.product.name[:80]}. Cancele o pedido."
            )
        if product.external_id != conversion.external_id:
            raise ConflictError(
                f"A página do produto mudou: {product.name[:80]}. Cancele o pedido e abra outro."
            )
        link = links.add_link(
            db,
            actor,
            product,
            AffiliateLinkCreate(
                url=urls[conversion.id],
                label=data.label,
                official_confirmed=data.official_confirmed,
            ),
        )
        flush_or_conflict(db, links.CONFLICTS)
        conversion.link_id, conversion.converted_url = link.id, link.url
        conversion.status, conversion.closed_at = ConversionStatus.COMPLETED, now
    db.commit()
    return list(conversions)


def cancel(db: Session, conversion_id: uuid.UUID) -> LinkConversion:
    conversion = db.scalar(
        select(LinkConversion)
        .where(LinkConversion.id == conversion_id)
        .options(selectinload(LinkConversion.product))
        .with_for_update()
    )
    if conversion is None:
        raise NotFoundError("Pedido não encontrado.")
    if conversion.status != ConversionStatus.OPEN:
        raise ConflictError("Este pedido já foi concluído ou cancelado.")
    conversion.status, conversion.closed_at = ConversionStatus.CANCELLED, datetime.now(UTC)
    db.commit()
    return conversion
