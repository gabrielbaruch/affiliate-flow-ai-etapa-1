# SPDX-License-Identifier: GPL-3.0-or-later
"""Como cada palavra escrita deve ser lida.

Números, preços e unidades são escritos por extenso: o Piper leria "R$ 129,90" errado e,
além disso, o tempo de cada palavra só pode ser conferido se a contagem for conhecida.
"""

import re

UNITS = ("zero um dois três quatro cinco seis sete oito nove dez onze doze treze quatorze quinze"
         " dezesseis dezessete dezoito dezenove").split()  # fmt: skip
TENS = "_ _ vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split()
HUNDREDS = ("_ cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos"
            " novecentos").split()  # fmt: skip
FEMININE = {"um": "uma", "dois": "duas"}
# singular e plural
MEASURES = {
    "cm": ("centímetro", "centímetros"),
    "mm": ("milímetro", "milímetros"),
    "m": ("metro", "metros"),
    "km": ("quilômetro", "quilômetros"),
    "g": ("grama", "gramas"),
    "kg": ("quilo", "quilos"),
    "mg": ("miligrama", "miligramas"),
    "ml": ("mililitro", "mililitros"),
    "l": ("litro", "litros"),
    "w": ("watt", "watts"),
    "v": ("volt", "volts"),
    "mah": ("miliampere-hora", "miliamperes-hora"),
    "gb": ("giga", "gigas"),
    "tb": ("tera", "teras"),
    "h": ("hora", "horas"),
    "min": ("minuto", "minutos"),
    "%": ("por cento", "por cento"),
}
# Nomes que a voz leria letra por letra ou com sons trocados.
NAMES = {"bluetooth": "blutufi", "wi-fi": "uai fai", "wifi": "uai fai"}
MONEY = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?")
NUMBER = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:([.,])(\d+))?([^\W\d_]+|%)?")
SPEAKABLE = re.compile(r"\w")
CLOSING = re.compile(r"[.,;:!?]+$")


def integer(value: int) -> str:
    """Até 999.999.999; acima disso, algarismo por algarismo."""
    if value < 20:
        return UNITS[value]
    if value < 100:
        ten, unit = divmod(value, 10)
        return TENS[ten] + (f" e {UNITS[unit]}" if unit else "")
    if value == 100:
        return "cem"
    if value < 1000:
        hundred, rest = divmod(value, 100)
        return HUNDREDS[hundred] + (f" e {integer(rest)}" if rest else "")
    if value < 1_000_000_000:
        size, one, many = (1000, "mil", "mil")
        if value >= 1_000_000:
            size, one, many = (1_000_000, "um milhão", "milhões")
        above, rest = divmod(value, size)
        text = one if above == 1 else f"{integer(above)} {many}"
        if not rest:
            return text
        joined = rest < 100 or (rest < 1000 and rest % 100 == 0)
        return f"{text} {'e ' if joined else ''}{integer(rest)}"
    return " ".join(UNITS[int(digit)] for digit in str(value))


def _plain(digits: str) -> int:
    return int(digits.replace(".", ""))


def _money(core: str) -> str | None:
    match = MONEY.fullmatch(core)
    if not match:
        return None
    reais, cents = _plain(match[1]), int((match[2] or "0").ljust(2, "0"))
    parts = []
    if reais or not cents:
        # "um milhão de reais", mas "mil reais".
        of = "de " if reais >= 1_000_000 and reais % 1_000_000 == 0 else ""
        parts.append(f"{integer(reais)} {of}{'real' if reais == 1 else 'reais'}")
    if cents:
        parts.append(f"{integer(cents)} {'centavo' if cents == 1 else 'centavos'}")
    return " e ".join(parts)


def _number(core: str, following: str) -> str | None:
    match = NUMBER.fullmatch(core)
    if not match:
        return None
    whole, mark, decimals, unit = match.groups()
    names = MEASURES.get(unit.lower()) if unit else MEASURES.get(following)
    if unit and not names:
        return None
    text = integer(_plain(whole))
    if mark:
        spoken = [UNITS[0]] * (len(decimals) - len(decimals.lstrip("0")))
        if decimals.strip("0"):
            spoken.append(integer(int(decimals)))
        text += f" {'vírgula' if mark == ',' else 'ponto'} {' '.join(spoken)}"
    elif not names and following.endswith(("as", "ades")) or following in ("vez", "hora", "peça"):
        words = text.split()
        words[-1] = FEMININE.get(words[-1], words[-1])
        text = " ".join(words)
    if unit:
        text += f" {names[_plain(whole) != 1 or bool(mark)]}"
    return text


def read(words: list[str]) -> list[str]:
    """Texto falado de cada palavra; vazio para o que não se lê, como um traço solto."""
    spoken: list[str] = []
    for index, word in enumerate(words):
        core = word.strip("\"'“”‘’()[]*")
        ending = CLOSING.search(core)
        pause = ending[0][0] if ending else ""
        core = core[: ending.start()] if ending else core
        following = CLOSING.sub("", words[index + 1]).lower() if index + 1 < len(words) else ""
        previous = words[index - 1] if index else ""

        text: str | None
        if core.lower() in NAMES:
            text = NAMES[core.lower()]
        elif core == "R$":
            # O valor, que vem depois, já diz "reais".
            text = "" if MONEY.fullmatch(following) else "reais"
        elif previous == "R$" or core.startswith("R$"):
            text = _money(core.removeprefix("R$"))
        elif core.lower() in MEASURES and NUMBER.fullmatch(CLOSING.sub("", previous)):
            text = MEASURES[core.lower()][CLOSING.sub("", previous) != "1"]
        else:
            text = _number(core, following)
        if text is None:
            # Barras e hífens viram espaço, para a voz não juntar as palavras.
            text = " ".join(re.sub(r"[/|+_#@&\\–—-]+", " ", core).split())
            text = re.sub(r"\d+", lambda match: f" {integer(int(match[0]))} ", text)
            text = " ".join(text.split())
        if not SPEAKABLE.search(text):
            text = ""
        if pause and not text:
            # Ponto solto: a pausa vale para a última palavra falada.
            last = next((n for n in range(index - 1, -1, -1) if spoken[n]), None)
            if last is not None:
                spoken[last] = CLOSING.sub("", spoken[last]) + pause
        spoken.append(text + pause if text else "")
    return spoken
