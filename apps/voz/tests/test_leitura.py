import pytest

from leitura import integer, read


def spoken(text):
    return " ".join(filter(None, read(text.split())))


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "zero"),
        (21, "vinte e um"),
        (100, "cem"),
        (129, "cento e vinte e nove"),
        (1000, "mil"),
        (1100, "mil e cem"),
        (1234, "mil duzentos e trinta e quatro"),
        (2005, "dois mil e cinco"),
        (1_000_000, "um milhão"),
        (2_500_000, "dois milhões quinhentos mil"),
    ],
)
def test_integers(value, expected):
    assert integer(value) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Preço informado: R$ 129,90. Confira.",
            "Preço informado: cento e vinte e nove reais e noventa centavos. Confira.",
        ),
        ("R$1,00", "um real"),
        ("R$ 1.299,05", "mil duzentos e noventa e nove reais e cinco centavos"),
        ("R$ 0,50", "cinquenta centavos"),
        ("Bateria de 20 horas", "Bateria de vinte horas"),
        ("2 horas e 1 peça", "duas horas e uma peça"),
        ("Cabo de 1,5 m, preto", "Cabo de um vírgula cinco metros, preto"),
        ("Cabo de 1 metro", "Cabo de um metro"),
        ("Pote 500ml", "Pote quinhentos mililitros"),
        ("100% algodão", "cem por cento algodão"),
        ("Bluetooth 5.3!", "blutufi cinco ponto três!"),
        ("Tinta 1,05", "Tinta um vírgula zero cinco"),
        ("Wi-Fi / USB-C — preto", "uai fai USB C preto"),
        ("“Fone” (novo)", "Fone novo"),
        ("Modelo A54", "Modelo A cinquenta e quatro"),
        ("Azul - .", "Azul."),
        ("10x20", "dez x vinte"),
    ],
)
def test_reading(text, expected):
    assert spoken(text) == expected


def test_each_written_word_has_one_reading():
    words = "R$ 10 / 2 kg - “ok” ... 3".split()
    assert len(read(words)) == len(words)
