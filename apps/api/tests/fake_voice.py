"""Voz de teste: um tom por fala, com cada palavra durando 0,4 s."""

import wave
from io import BytesIO

import numpy

from app.modules.voice.base import Speech, Voice, VoiceError, Word

RATE = 22_050
WORD_SECONDS = 0.4


class FakeVoice:
    key = "fake"
    label = "Voz de teste"
    voices = (Voice("cadu", "Cadu", "Teste."), Voice("jeff", "Jeff", "Teste."))

    def __init__(self) -> None:
        self.offline = False
        self.extra = 0.0
        self.said: list[str] = []

    def unavailable_reason(self):
        return "Fora do ar." if self.offline else None

    def speak(self, text, voice, speed):
        if self.offline:
            raise VoiceError("O serviço de voz está fora do ar.")
        self.said.append(text)
        length = WORD_SECONDS * 100 / speed
        words = text.split()
        seconds = len(words) * length + self.extra
        times = numpy.arange(round(seconds * RATE)) / RATE
        samples = (numpy.sin(2 * numpy.pi * 440 * times) * 12_000).astype("<i2")
        buffer = BytesIO()
        with wave.open(buffer, "wb") as file:
            file.setparams((1, 2, RATE, 0, "NONE", ""))
            file.writeframes(samples.tobytes())
        return Speech(
            buffer.getvalue(),
            seconds,
            tuple(Word(w, n * length, (n + 1) * length) for n, w in enumerate(words)),
        )
