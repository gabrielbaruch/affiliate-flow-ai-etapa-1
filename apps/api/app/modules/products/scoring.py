"""Pontuação comercial de 0 a 100, calculada só com dados informados pelo usuário.

Os pesos e as referências abaixo são critérios fixos do sistema, não estatísticas de mercado.
Não há estimativa de vendas, procura ou concorrência. Sem comissão informada, não há nota.
"""

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel

EARNING_POINTS, EARNING_REFERENCE = Decimal(45), Decimal(30)  # R$ por venda
RATE_POINTS, RATE_REFERENCE = Decimal(25), Decimal(15)  # %
LINK_POINTS, IMAGE_POINTS, CATEGORY_POINTS = Decimal(10), Decimal(5), Decimal(5)
FRESH_POINTS, FRESH_DAYS, STALE_DAYS = Decimal(10), 7, 30


class ScoreFactor(BaseModel):
    key: str
    label: str
    points: Decimal | None
    max_points: Decimal
    reason: str
    rule: str


class Score(BaseModel):
    value: Decimal | None
    missing: list[str]
    factors: list[ScoreFactor]


def _round(value: Decimal, places: str = "0.1") -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def format_br(value: Decimal, places: str = "0.01") -> str:
    text = f"{_round(value, places):,}"
    return text.translate(str.maketrans(",.", ".,"))


def _proportional(value: Decimal, reference: Decimal, max_points: Decimal) -> Decimal:
    return _round(min(value / reference, Decimal(1)) * max_points)


def calculate_score(
    *,
    price: Decimal | None,
    commission_percent: Decimal | None,
    has_link: bool,
    has_image: bool,
    has_category: bool,
    values_checked_at: datetime,
    now: datetime,
) -> Score:
    rated = commission_percent is not None
    known = rated and price is not None
    earning = price * commission_percent / 100 if known else None
    missing = [
        field
        for field, present in (("price", price is not None), ("commission_percent", rated))
        if not present
    ]
    not_informed = "Comissão não informada."

    done = [
        text
        for present, text in (
            (has_link, "link oficial"),
            (has_image, "imagem autorizada"),
            (has_category, "categoria"),
        )
        if present
    ]
    pending = [
        text
        for present, text in (
            (has_link, "link oficial"),
            (has_image, "imagem autorizada"),
            (has_category, "categoria"),
        )
        if not present
    ]
    readiness = [f"Tem: {', '.join(done)}."] if done else []
    readiness += [f"Falta: {', '.join(pending)}."] if pending else []

    days = max((now - values_checked_at).days, 0)
    freshness = min(max(Decimal(STALE_DAYS - days) / (STALE_DAYS - FRESH_DAYS), 0), 1)
    checked = "hoje" if days == 0 else f"há {days} dia{'s' if days > 1 else ''}"

    factors = [
        ScoreFactor(
            key="earning",
            label="Ganho por venda",
            points=_proportional(earning, EARNING_REFERENCE, EARNING_POINTS) if known else None,
            max_points=EARNING_POINTS,
            reason=f"R$ {format_br(price)} × {format_br(commission_percent)}%"
            f" = R$ {format_br(earning)} por venda."
            if known
            else ("Preço não informado." if rated else not_informed),
            rule=f"Proporcional; pontuação máxima a partir de R$ {format_br(EARNING_REFERENCE)}.",
        ),
        ScoreFactor(
            key="rate",
            label="Taxa de comissão",
            points=_proportional(commission_percent, RATE_REFERENCE, RATE_POINTS)
            if rated
            else None,
            max_points=RATE_POINTS,
            reason=f"Comissão informada de {format_br(commission_percent)}%."
            if rated
            else not_informed,
            rule=f"Proporcional; pontuação máxima a partir de {RATE_REFERENCE}%.",
        ),
        ScoreFactor(
            key="readiness",
            label="Pronto para divulgar",
            points=_round(
                has_link * LINK_POINTS + has_image * IMAGE_POINTS + has_category * CATEGORY_POINTS
            ),
            max_points=LINK_POINTS + IMAGE_POINTS + CATEGORY_POINTS,
            reason=" ".join(readiness),
            rule=f"Link oficial vale {LINK_POINTS}, imagem {IMAGE_POINTS}"
            f" e categoria {CATEGORY_POINTS}.",
        ),
        ScoreFactor(
            key="freshness",
            label="Atualidade dos valores",
            points=_round(freshness * FRESH_POINTS) if len(missing) < 2 else None,
            max_points=FRESH_POINTS,
            reason=f"Preço e comissão conferidos {checked}."
            if len(missing) < 2
            else "Preço e comissão não informados.",
            rule=f"Máxima até {FRESH_DAYS} dias; cai até zero em {STALE_DAYS} dias.",
        ),
    ]
    return Score(
        value=sum((factor.points for factor in factors), Decimal(0)) if known else None,
        missing=missing,
        factors=factors,
    )
