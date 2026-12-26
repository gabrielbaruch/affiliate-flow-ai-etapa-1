"""Liga a voz às cenas: a duração de cada fala define a cena e o tempo das legendas."""

import math
import wave
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

from app.modules.video.schemas import MAX_SECONDS, Scene, VideoSpec
from app.modules.voice.base import Speech, VoiceError
from app.modules.voice.registry import provider_of

# Respiro antes e depois de cada fala.
LEAD, TAIL = 0.12, 0.28
MAX_SCENE_SECONDS = 30


def speeches(spec: VideoSpec) -> list[Speech | None]:
    """Uma fala por cena, na ordem. None nas cenas sem texto ou sem voz escolhida."""
    if spec.voice is None:
        return [None] * len(spec.scenes)
    provider = provider_of(spec.voice)

    def speak(scene: Scene) -> Speech | None:
        if not any(char.isalnum() for char in scene.spoken):
            return None
        return provider.speak(scene.spoken, spec.voice, spec.voice_speed)

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(speak, spec.scenes))


def needed_seconds(speech: Speech) -> float:
    """Arredonda para cima, para a voz nunca ser cortada."""
    return max(math.ceil((LEAD + speech.seconds + TAIL) * 10 - 1e-6) / 10, 1)


def fit_to_voice(spec: VideoSpec, *, limit: bool = True) -> VideoSpec:
    """Devolve as cenas com a duração da fala. Quem não fala mantém a própria duração.

    limit=False aceita passar da duração máxima, para quem ainda vai cortar cenas.
    """
    if spec.voice is None:
        return spec
    scenes = []
    for number, (scene, speech) in enumerate(zip(spec.scenes, speeches(spec), strict=True), 1):
        if speech:
            seconds = needed_seconds(speech)
            if seconds > MAX_SCENE_SECONDS:
                raise VoiceError(f"Cena {number}: a fala passa de 30 segundos. Divida o texto.")
            scene = scene.model_copy(update={"seconds": seconds})
        scenes.append(scene)
    fitted = spec.model_copy(update={"scenes": scenes})
    if limit and fitted.seconds > MAX_SECONDS:
        raise VoiceError("Com a voz, o vídeo passa de 3 minutos. Encurte os textos.")
    return fitted


def write_track(path: Path, spoken: list[Speech | None], starts: list[float]) -> None:
    """Junta as falas em um arquivo, cada uma no início da sua cena."""
    with wave.open(str(path), "wb") as target:
        rate = 0
        for speech, start in zip(spoken, starts, strict=True):
            if speech is None:
                continue
            with wave.open(BytesIO(speech.audio)) as source:
                if not rate:
                    rate = source.getframerate()
                    target.setparams((1, 2, rate, 0, "NONE", ""))
                elif source.getframerate() != rate:
                    raise VoiceError("A voz devolveu áudios de formatos diferentes.")
                silence = round((start + LEAD) * rate) - target.getnframes()
                target.writeframes(bytes(2 * max(silence, 0)))
                target.writeframes(source.readframes(source.getnframes()))
