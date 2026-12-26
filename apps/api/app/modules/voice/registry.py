from app.modules.voice.base import Voice, VoiceProvider
from app.modules.voice.local import LocalVoice

_providers: list[VoiceProvider] = [LocalVoice()]


def all_providers() -> list[VoiceProvider]:
    return list(_providers)


def provider_of(voice: str) -> VoiceProvider | None:
    for provider in _providers:
        if any(item.key == voice for item in provider.voices):
            return provider
    return None


def all_voices() -> list[Voice]:
    return [voice for provider in _providers for voice in provider.voices]
