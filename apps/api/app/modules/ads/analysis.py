"""Separa o que se sabe do produto do que é só provável para o tipo dele."""

from dataclasses import dataclass

from app.modules.ads.knowledge import Niche, Trait, find_niche, find_traits
from app.modules.ads.reading import commercial_name
from app.modules.content.brief import Brief


@dataclass(frozen=True)
class Insight:
    brief: Brief
    name: str
    niche: Niche
    traits: tuple[Trait, ...]

    @property
    def place(self) -> str:
        return "na Shopee" if self.brief.platform == "shopee" else "no Mercado Livre"

    def benefit_of(self, feature: str) -> str | None:
        traits = find_traits(feature)
        return traits[0].benefit if traits else None

    @property
    def benefits(self) -> list[str]:
        return [trait.benefit for trait in self.traits] + [
            f"{text}." for text in self.niche.benefits
        ]


def build_insight(brief: Brief) -> Insight:
    return Insight(
        brief,
        commercial_name(brief.name),
        find_niche(brief.name, brief.category),
        tuple(find_traits("\n".join((brief.name, *brief.features)))),
    )


def suggestions(insight: Insight, *, confirmed_category: bool) -> list[tuple[str, str, list[str]]]:
    niche, features = insight.niche, insight.brief.features
    # Sem comparar com outros produtos, só dá para dizer o que vale destacar.
    highlights = [f"Destacar: {feature}" for feature in features[:4]]
    arguments = [f"{trait.label}: {trait.benefit}" for trait in insight.traits[:4]]
    arguments += [f"Mostrar o produto em uso: {niche.demos[0].speech}"]
    return [
        item
        for item in (
            ("commercial_name", "Nome comercial", [insight.name]),
            (
                "category",
                "Categoria",
                [niche.label] if niche.label and not confirmed_category else [],
            ),
            ("benefits", "Benefícios", insight.benefits),
            ("differentials", "Diferenciais", highlights),
            ("problem", "Problema que resolve", [niche.problem]),
            ("audience", "Público potencial", [_capital(text) for text in niche.audience]),
            ("arguments", "Argumentos de venda", arguments),
            (
                "objections",
                "Possíveis objeções",
                [f"{_capital(doubt)}: {answer}" for doubt, answer in niche.doubts],
            ),
            ("demonstration", "Ideias de demonstração", [d.speech for d in niche.demos]),
            ("scenes", "Cenas publicitárias", [f"{_capital(d.visual)}." for d in niche.demos]),
        )
        if item[2]
    ]


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]
