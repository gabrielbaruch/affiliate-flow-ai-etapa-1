from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.modules.products.scoring import calculate_score

NOW = datetime(2026, 1, 31, 12, tzinfo=UTC)


def score(**overrides):
    values = {
        "price": Decimal("100"),
        "commission_percent": Decimal("10"),
        "has_link": True,
        "has_image": True,
        "has_category": True,
        "values_checked_at": NOW,
        "now": NOW,
    } | overrides
    return calculate_score(**values)


def points(result):
    return {factor.key: factor.points for factor in result.factors}


def test_known_example_is_explained():
    result = score()
    # 10/30 de 45 + 10/15 de 25 + 20 + 10
    assert points(result) == {
        "earning": Decimal("15.0"),
        "rate": Decimal("16.7"),
        "readiness": Decimal("20.0"),
        "freshness": Decimal("10.0"),
    }
    assert result.value == Decimal("61.7")
    assert result.factors[0].reason == "R$ 100,00 × 10,00% = R$ 10,00 por venda."
    assert all(factor.reason and factor.rule for factor in result.factors)


def test_without_commission_there_is_no_score():
    result = score(commission_percent=None)
    assert result.value is None
    assert result.missing == ["commission_percent"]
    assert points(result)["earning"] is None
    assert points(result)["rate"] is None


def test_zero_commission_is_data_not_absence():
    result = score(commission_percent=Decimal(0))
    assert result.value == Decimal("30.0")


def test_limits():
    best = score(price=Decimal("9999999.99"), commission_percent=Decimal(100))
    assert best.value == Decimal("100.0")
    worst = score(
        commission_percent=Decimal(0),
        has_link=False,
        has_image=False,
        has_category=False,
        values_checked_at=NOW - timedelta(days=400),
    )
    assert worst.value == 0


@pytest.mark.parametrize(
    ("days", "expected"), [(0, "10.0"), (7, "10.0"), (8, "9.6"), (30, "0.0"), (90, "0.0")]
)
def test_freshness_decay(days, expected):
    result = score(values_checked_at=NOW - timedelta(days=days))
    assert points(result)["freshness"] == Decimal(expected)


def test_value_is_the_sum_of_visible_factors():
    for cents in range(1, 6000, 37):
        result = score(price=Decimal(cents) / 10, commission_percent=Decimal("7.35"))
        assert result.value == sum(points(result).values())
        assert all(f.points <= f.max_points for f in result.factors)
