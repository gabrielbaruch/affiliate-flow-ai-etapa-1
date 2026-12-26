import pytest

from app.modules.content.claims import find_issues, find_personal_claims

FACTS = (
    "Fone Bluetooth X200\nShopee\nÁudio\nR$ 1.234,56\nBateria de 20 horas\nResistente a respingos"
)


def kinds(text, caption="Contém link de afiliado."):
    return [
        issue.kind.value for issue in find_issues({"hook": text, "caption": caption}, [], FACTS)
    ]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Eu testei e aprovei", "experience"),
        ("Uso todo dia no trabalho", "experience"),
        ("Na minha opinião compensa", "experience"),
        ("CLIENTES SATISFEITOS RECOMENDAM", "testimonial"),
        ("Quem comprou adorou", "testimonial"),
        ("É o mais vendido da loja", "testimonial"),
        ("O melhor fone", "claim"),
        ("Com frete grátis", "claim"),
        ("Últimas unidades!", "claim"),
        ("Produto original", "claim"),
        ("À prova d'água", "claim"),
        ("Bateria de 40 horas", "number"),
        ("Só R$ 999,00", "number"),
    ],
)
def test_unsupported_text_is_flagged(text, kind):
    assert kind in kinds(text)


@pytest.mark.parametrize(
    "text",
    [
        "Bateria de 20 horas",
        "Resistente a respingos",
        "Preço informado: R$ 1.234,56.",
        "Fone Bluetooth X200, direto ao ponto",
        "[Cena 3 · 0 a 15 s]\nFone na tela",
        "1. Abra o link\n2. Confira o anúncio",
        "Confira as avaliações dos compradores na página.",
        "",
    ],
)
def test_supported_text_is_accepted(text):
    assert kinds(text) == []


def test_excerpt_keeps_original_spelling_and_does_not_repeat():
    issues = find_issues(
        {"hook": "Últimas unidades! ÚLTIMAS UNIDADES!", "caption": "#publi"}, [], FACTS
    )
    assert [(i.field, i.excerpt) for i in issues] == [("hook", "Últimas unidades")]


def test_disclosure_can_be_in_caption_or_hashtags():
    assert "disclosure" in kinds("Oi", caption="Veja o fone")
    assert find_issues({"caption": "Veja o fone"}, ["#publi"], FACTS) == []


def test_personal_claims_in_features():
    assert find_personal_claims("Já usei e funciona") == "usei"
    assert find_personal_claims("Uso interno e externo") is None
