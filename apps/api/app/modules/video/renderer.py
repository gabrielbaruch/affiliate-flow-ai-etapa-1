"""Monta o MP4: uma etapa por cena, depois a junção com o áudio e a verificação do arquivo.

Não conhece banco nem fila. Recebe arquivos locais e grava um arquivo local.
"""

import hashlib
import math
import threading
import time
from collections.abc import Callable
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from PIL import Image

from app.core import ffmpeg
from app.modules.video.overlays import (
    CaptionPart,
    badges_layer,
    caption_image,
    foreground,
    split_caption,
    still,
    text_layer,
    words_image,
    words_top,
)
from app.modules.video.templates import HEIGHT, WIDTH, Template

FPS = 30
SAMPLE_RATE = 48_000
SAMPLES_PER_FRAME = SAMPLE_RATE // FPS
ZOOM = 0.08
MUSIC_FADE_SECONDS = 1.5
# Ritmo dinâmico: a mesma foto muda de recorte a cada trecho, com corte seco.
SHOT_SECONDS = 2.2
DYNAMIC_ZOOM = 0.16
MOVES = ("zoom_in", "detail", "pan_left", "zoom_out", "pan_right", "pan_up")
TRANSITION_SECONDS = 0.3
TRANSITIONS = {
    "fade": "fade",
    "slide_left": "smoothleft",
    "slide_up": "smoothup",
    "zoom": "zoomin",
    "circle": "circleopen",
}
TEXT_ENTRY_SECONDS = 0.3
EFFECT_SECONDS = 0.45
TO_VIDEO = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
DEADLINE_SECONDS = 25 * 60


class RenderError(Exception):
    """Falha explicada ao usuário; detail guarda a saída técnica."""

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail


class _Stopped(Exception):
    """Outra cena falhou ou a tarefa foi cancelada: esta não precisa terminar."""


@dataclass(frozen=True)
class Profile:
    key: str
    scale: float
    preset: str
    crf: int
    maxrate: str
    bufsize: str

    @property
    def width(self) -> int:
        return round(WIDTH * self.scale)

    @property
    def height(self) -> int:
        return round(HEIGHT * self.scale)


# Medido com foto real: veryfast e crf 18 dão a qualidade e o tamanho de medium e crf 20, na
# metade do tempo.
PROFILES = {
    "preview": Profile("preview", 0.5, "ultrafast", 28, "2M", "4M"),
    "export": Profile("export", 1, "veryfast", 18, "8M", "16M"),
    "export720": Profile("export720", 2 / 3, "veryfast", 18, "5M", "10M"),
}


@dataclass(frozen=True)
class Source:
    path: Path
    kind: str
    content_type: str


@dataclass(frozen=True)
class SceneInput:
    frames: int
    source: Source | None = None
    text: str = ""
    caption: str = ""
    cover: bool = True
    motion: bool = True
    clip_start: float = 0
    clip_volume: float = 0
    move: str = "zoom_in"
    transition: str = "cut"
    # Legendas já medidas na voz. Sem elas, o tempo é proporcional ao texto.
    captions: tuple[CaptionPart, ...] = ()

    @property
    def seconds(self) -> float:
        return self.frames / FPS


@dataclass(frozen=True)
class RenderInput:
    template: Template
    scenes: list[SceneInput]
    disclosure: bool = True
    narration: Source | None = None
    narration_volume: float = 1
    soundtrack: Source | None = None
    soundtrack_volume: float = 0.2
    # Narração do sistema: precisa ser nivelada, ao contrário de um áudio já pronto.
    narration_is_voice: bool = False
    caption_words: bool = False
    dynamic: bool = False
    effects: bool = False
    simulation: bool = False

    @property
    def frames(self) -> int:
        return sum(scene.frames for scene in self.scenes)


@dataclass(frozen=True)
class RenderResult:
    size_bytes: int
    sha256: str
    width: int
    height: int
    duration_ms: int
    has_sound: bool


def _view(move: str, progress: str, amount: float) -> tuple[str, str, str]:
    """Expressões de zoom, x e y do zoompan. progress vai de 0 a 1."""
    center_x, center_y = "iw/2-iw/zoom/2", "ih/2-ih/zoom/2"
    wide, tall = "(iw-iw/zoom)", "(ih-ih/zoom)"
    match move:
        case "zoom_out":
            return f"1+{amount}*(1-{progress})", center_x, center_y
        case "pan_left":
            return f"{1 + amount}", f"{wide}*(1-{progress})", center_y
        case "pan_right":
            return f"{1 + amount}", f"{wide}*{progress}", center_y
        case "pan_up":
            return f"{1 + amount}", center_x, f"{tall}*(1-{progress})"
        case "detail":
            return f"1.3+{amount}*{progress}", center_x, center_y
    return f"1+{amount}*{progress}", center_x, center_y


def zoompan_views(scene: SceneInput, dynamic: bool) -> tuple[str, str, str]:
    if not scene.motion:
        return _view("zoom_in", "0", 0)
    shots = max(round(scene.seconds / SHOT_SECONDS), 1) if dynamic else 1
    amount = DYNAMIC_ZOOM if dynamic else ZOOM
    first = MOVES.index(scene.move)
    views, starts = [], [scene.frames * n // shots for n in range(shots + 1)]
    for number in range(shots):
        start, end = starts[number], starts[number + 1]
        progress = f"(on-{start})/{end - start}" if start else f"on/{end}"
        views.append(_view(MOVES[(first + number) % len(MOVES)], f"({progress})", amount))
    joined = list(views[-1])
    for number in range(shots - 2, -1, -1):
        for axis in range(3):
            joined[axis] = f"if(lt(on,{starts[number + 1]}),{views[number][axis]},{joined[axis]})"
    return tuple(joined)


class _Renderer:
    def __init__(
        self,
        data: RenderInput,
        profile: Profile,
        folder: Path,
        on_progress: Callable[[int], None],
        parallel: int,
    ) -> None:
        self.data = data
        self.profile = profile
        self.folder = folder
        self.on_progress = on_progress
        self.parallel = parallel
        self.stopped = threading.Event()
        self.drawn: dict[int, int] = {}
        self.deadline = time.monotonic() + DEADLINE_SECONDS

    def _ffmpeg(
        self, args: list[str], failure: str, first: int, last: int, frames: int
    ) -> dict[str, str]:
        """first e last: trecho do progresso total (0 a 100) coberto por esta etapa."""

        def advance(progress: dict[str, str]) -> None:
            done = min(int(progress.get("frame") or 0) / frames, 1)
            self.on_progress(int(first + (last - first) * done))

        self.on_progress(first)
        return self._run(args, failure, advance)

    def _draw(self, args: list[str], part: int, failure: str) -> None:
        """Como _ffmpeg, para as linhas de execução das cenas: só anota os quadros prontos."""

        def advance(progress: dict[str, str]) -> None:
            if self.stopped.is_set():
                raise _Stopped
            self.drawn[part] = int(progress.get("frame") or 0)

        self._run(args, failure, advance)

    def _run(
        self, args: list[str], failure: str, advance: Callable[[dict[str, str]], None]
    ) -> dict[str, str]:
        try:
            return ffmpeg.run(
                args, timeout=max(self.deadline - time.monotonic(), 1), on_progress=advance
            )
        except ffmpeg.FfmpegError as exc:
            if exc.timed_out:
                raise RenderError(
                    "A renderização passou do tempo limite. Use menos cenas ou clipes menores.",
                    exc.detail,
                ) from exc
            if "No space left on device" in exc.detail:
                raise RenderError("Falta espaço em disco para gerar o vídeo.", exc.detail) from exc
            detail = exc.detail.replace(f"{self.folder}/", "")
            raise RenderError(failure, detail) from exc

    def _save(self, image: Image.Image, name: str) -> Path:
        if image.size != (self.profile.width, self.profile.height):
            image = image.resize(
                (self.profile.width, self.profile.height), Image.Resampling.LANCZOS
            )
        path = self.folder / name
        image.save(path, compress_level=1)
        return path

    def _video_args(self) -> list[str]:
        p = self.profile
        # Todas as cenas usam os mesmos parâmetros, condição para juntá-las sem recodificar.
        return [
            *("-c:v", "libx264", "-preset", p.preset, "-crf", str(p.crf)),
            *("-maxrate", p.maxrate, "-bufsize", p.bufsize, "-profile:v", "high"),
            *("-pix_fmt", "yuv420p", "-g", str(FPS * 2), "-r", str(FPS)),
            *("-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"),
            *("-color_range", "tv", "-video_track_timescale", str(FPS * 512)),
        ]

    def _media_chain(self, scene: SceneInput, index: int) -> tuple[list[str], str]:
        """Argumentos de entrada e filtros que deixam a mídia no tamanho da moldura."""
        scale = self.profile.scale
        width, height = (round(side * scale / 2) * 2 for side in self.data.template.frame[2:])
        source = scene.source
        if source.kind == "image":
            # O dobro do tamanho deixa a aproximação suave, sem tremor.
            factor = 2 if scene.motion else 1
            size = (width * factor, height * factor)
            path = self.folder / f"foto{index}.png"
            try:
                still(source.path, size, cover=scene.cover).save(path, compress_level=1)
            except OSError as exc:
                raise RenderError(f"Cena {index}: não foi possível ler a imagem.") from exc
            zoom, x, y = zoompan_views(scene, self.data.dynamic)
            return ["-i", str(path)], (
                f"zoompan=z='{zoom}':x='{x}':y='{y}':d={scene.frames}:s={width}x{height}:fps={FPS}"
            )
        args = [
            "-ss",
            f"{scene.clip_start:.3f}",
            *ffmpeg.source_args(source.path, source.content_type),
        ]
        cover = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
        # Clipe mais curto que a cena: o último quadro fica parado até o fim.
        hold = "setsar=1,tpad=stop_mode=clone:stop=-1"
        if scene.cover:
            return args, f"setpts=PTS-STARTPTS,fps={FPS},{cover},{hold}"
        small = f"{max(width // 16, 1) * 2}:{max(height // 16, 1) * 2}"
        return args, (
            f"setpts=PTS-STARTPTS,fps={FPS},split[a][b];"
            f"[a]{cover},scale={small},gblur=sigma=14,scale={width}:{height},setsar=1[blur];"
            f"[b]scale={width}:{height}:force_original_aspect_ratio=decrease,setsar=1[whole];"
            f"[blur][whole]overlay=(W-w)/2:(H-h)/2,{hold}"
        )

    def _words_args(self, index: int, scene: SceneInput) -> list[str]:
        """Uma sequência de imagens: a legenda grande, trocando a palavra em destaque."""
        template, scale = self.data.template, self.profile.scale
        entries: list[tuple[Path, float]] = []

        def add(text: str, current: int | None, start: float) -> None:
            image = words_image(template, text, current)
            size = (self.profile.width, round(image.height * scale / 2) * 2)
            path = self.folder / f"palavra{index}_{len(entries)}.png"
            image.resize(size, Image.Resampling.LANCZOS).save(path, compress_level=1)
            entries.append((path, start))

        add("", None, 0)
        for part in self._captions(scene):
            if not part.words:
                add(part.text, None, part.start)
            for number, (start, end) in enumerate(part.words):
                if end > start or len(part.words) == 1:
                    add(part.text, number, start)
            add("", None, part.end)
        lines = ["ffconcat version 1.0"]
        starts = [round(start * FPS) for _, start in entries] + [scene.frames]
        used = None
        for (path, _), start, end in zip(entries, starts[:-1], starts[1:], strict=True):
            if end > start:
                used = path.name
                lines += [f"file '{used}'", f"duration {(end - start) / FPS:.6f}"]
        # O demuxer ignora a última duração se o arquivo não se repetir.
        listing = self.folder / f"palavras{index}.txt"
        listing.write_text("\n".join([*lines, f"file '{used}'", ""]))
        return ["-f", "concat", "-i", str(listing)]

    def _captions(self, scene: SceneInput) -> list[CaptionPart]:
        return list(scene.captions) or split_caption(
            self.data.template, scene.caption, scene.seconds, short=self.data.caption_words
        )

    def _entry_frames(self, index: int) -> int:
        """Quadros do começo da cena em que a anterior ainda aparece."""
        scene = self.data.scenes[index - 1]
        if index == 1 or scene.transition == "cut":
            return 0
        return math.ceil(min(TRANSITION_SECONDS, scene.seconds / 3) * FPS - 1e-6)

    def _layers(self, index: int, scene: SceneInput) -> tuple[list[str], list[str], str]:
        """Entradas, filtros e saída da cena inteira, sem fusão nem transição."""
        template, profile = self.data.template, self.profile
        background = template.background.replace("#", "0x")
        inputs: list[str] = []
        steps = [
            f"color=c={background}:s={profile.width}x{profile.height}:r={FPS},format=gbrp[base]"
        ]
        layers = 0
        previous = "base"
        if scene.source:
            media_args, chain = self._media_chain(scene, index)
            inputs += media_args
            x, y = (round(side * profile.scale) for side in template.frame[:2])
            steps.append(f"[0:v]{chain}[media]")
            steps.append(f"[base][media]overlay={x}:{y}:format=gbrp[withmedia]")
            previous, layers = "withmedia", 1

        def add_layer(image: Image.Image, enable: str = "") -> None:
            nonlocal previous, layers
            path = self._save(image, f"camada{index}_{layers}.png")
            inputs.extend(("-i", str(path)))
            steps.append(f"[{previous}][{layers}:v]overlay=0:0:format=gbrp{enable}[l{layers}]")
            previous, layers = f"l{layers}", layers + 1

        has_media = scene.source is not None
        add_layer(
            foreground(
                template,
                scene.text,
                has_media=has_media,
                disclosure=self.data.disclosure,
                simulation=self.data.simulation,
                draw_text=not self.data.dynamic,
            )
        )
        if self.data.dynamic and scene.text:
            # O texto sobe e aparece no começo da cena.
            entry = min(TEXT_ENTRY_SECONDS, scene.seconds / 3)
            path = self._save(text_layer(template, scene.text, has_media=has_media),
                              f"texto{index}.png")  # fmt: skip
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{entry + 0.1:.3f}"]
            inputs += ["-i", str(path)]
            steps.append(f"[{layers}:v]format=rgba,fade=t=in:st=0:d={entry:.3f}:alpha=1[text]")
            rise = round(70 * profile.scale)
            steps.append(
                f"[{previous}][text]overlay=x=0:eof_action=repeat:format=gbrp"
                f":y='{rise}*pow(max(1-t/{entry:.3f},0),3)'[l{layers}]"
            )
            previous, layers = f"l{layers}", layers + 1
        if self.data.caption_words and scene.caption:
            inputs += self._words_args(index, scene)
            top = round(words_top(template) * profile.scale)
            steps.append(
                f"[{layers}:v]format=rgba[words];"
                f"[{previous}][words]overlay=0:{top}:eof_action=repeat:format=gbrp[l{layers}]"
            )
            previous, layers = f"l{layers}", layers + 1
        else:
            for part in self._captions(scene):
                enable = f":enable='gte(t,{part.start:.4f})*lt(t,{part.end:.4f})'"
                add_layer(caption_image(template, part.text), enable)
        return inputs, steps, previous

    def _fade(self, scene: SceneInput) -> str:
        template = self.data.template
        fade = min(template.fade_seconds, scene.seconds / 4)
        if not fade or self.data.dynamic:
            return "null"
        color = template.background.replace("#", "0x")
        return (
            f"fade=t=in:st=0:d={fade:.3f}:c={color},"
            f"fade=t=out:st={scene.seconds - fade:.3f}:d={fade:.3f}:c={color}"
        )

    def _body(self, index: int) -> None:
        """A cena, sem os quadros em que ela se mistura com a anterior.

        Esses primeiros quadros ficam guardados sem perdas, na mesma passada, para a transição.
        """
        scene = self.data.scenes[index - 1]
        inputs, steps, last = self._layers(index, scene)
        entry = self._entry_frames(index)
        extras: list[str] = []
        if entry:
            steps.append(f"[{last}]split[whole][start]")
            steps.append(f"[start]trim=end_frame={entry},format=gbrp[first]")
            extras += ["-map", "[first]", "-an", "-c:v", "utvideo"]
            extras.append(str(self.folder / f"comeco{index}.nut"))
            last = "whole"
        cut = f"trim=start_frame={entry},setpts=PTS-STARTPTS"
        steps.append(f"[{last}]{self._fade(scene)},{cut},{TO_VIDEO}[out]")
        args = [*inputs, "-filter_complex", ";".join(steps), "-map", "[out]", "-an"]
        args += ["-frames:v", str(scene.frames - entry), *self._video_args()]
        args += [str(self.folder / f"cena{index}.mp4"), *extras]
        self._draw(args, index, f"Cena {index}: não foi possível montar a imagem.")

    def _last_frame(self, index: int) -> Path:
        target = self.folder / f"fim{index}.bmp"
        source = ["-sseof", "-0.5", "-i", str(self.folder / f"cena{index}.mp4")]
        color = "scale=in_color_matrix=bt709:in_range=tv,format=bgr24"
        failure = f"Cena {index + 1}: não foi possível montar a transição."
        self._run([*source, "-vf", color, "-update", "1", str(target)], failure, lambda _: None)
        return target

    def _entry(self, index: int) -> None:
        """Só a transição: do último quadro da cena anterior para o começo desta."""
        scene = self.data.scenes[index - 1]
        seconds = min(TRANSITION_SECONDS, scene.seconds / 3)
        after = self.folder / f"comeco{index}.nut"
        inputs = ["-loop", "1", "-framerate", str(FPS), "-t", f"{seconds:.3f}"]
        inputs += ["-i", str(self._last_frame(index - 1)), "-i", str(after)]
        same = f"fps={FPS},format=gbrp,setsar=1,settb=1/{FPS}"
        steps = [
            f"[0:v]{same}[before]",
            f"[1:v]{same}[after]",
            f"[before][after]xfade=transition={TRANSITIONS[scene.transition]}"
            f":duration={seconds:.3f}:offset=0[joined]",
        ]
        last = "joined"
        if self.data.disclosure or self.data.simulation:
            # Os avisos não saem de cena com a imagem anterior.
            notices = badges_layer(disclosure=self.data.disclosure, simulation=self.data.simulation)
            inputs += ["-i", str(self._save(notices, f"avisos{index}.png"))]
            enable = f"enable='lt(t,{seconds:.3f})'"
            steps.append(f"[joined][2:v]overlay=0:0:format=gbrp:{enable}[noticed]")
            last = "noticed"
        steps.append(f"[{last}]{self._fade(scene)},{TO_VIDEO}[out]")
        args = [*inputs, "-filter_complex", ";".join(steps), "-map", "[out]", "-an"]
        args += ["-frames:v", str(self._entry_frames(index)), *self._video_args()]
        args.append(str(self.folder / f"entrada{index}.mp4"))
        self._draw(args, -index, f"Cena {index}: não foi possível montar a transição.")
        after.unlink()

    def _together(self, tasks: list[Callable[[], None]]) -> None:
        """Roda as tarefas lado a lado. O progresso sai daqui, porque quem o recebe usa o banco."""
        with ThreadPoolExecutor(self.parallel) as pool:
            futures = [pool.submit(task) for task in tasks]
            try:
                while True:
                    done, waiting = wait(futures, timeout=0.5, return_when=FIRST_EXCEPTION)
                    for future in futures:
                        if future in done:
                            future.result()
                    if not waiting:
                        return
                    self.on_progress(88 * sum(self.drawn.copy().values()) // self.data.frames)
            except BaseException:
                self.stopped.set()
                pool.shutdown(wait=False, cancel_futures=True)
                raise

    def _clip_audio(self, index: int, scene: SceneInput) -> Path | None:
        source = scene.source
        if not (source and source.kind == "video" and scene.clip_volume):
            return None
        if not ffmpeg.has_audio(source.path, source.content_type):
            return None
        target = self.folder / f"som{index}.wav"
        samples = scene.frames * SAMPLES_PER_FRAME
        args = ["-ss", f"{scene.clip_start:.3f}"]
        args += ffmpeg.source_args(source.path, source.content_type)
        args += ["-map", "0:a:0", "-af"]
        args += [
            f"aresample={SAMPLE_RATE},volume={scene.clip_volume:.2f},atrim=end_sample={samples}"
        ]
        args += ["-ac", "2", "-c:a", "pcm_s16le", str(target)]
        failure = f"Cena {index}: não foi possível ler o som do vídeo."
        percent = 88
        self._ffmpeg(args, failure, percent, percent, 1)
        return target

    def _whoosh(self) -> Path:
        """Efeito de passagem feito aqui mesmo, com ruído filtrado: não há licença de terceiros."""
        target = self.folder / "passagem.wav"
        noise = f"anoisesrc=d={EFFECT_SECONDS}:c=pink:r={SAMPLE_RATE}:a=0.6:seed=7"
        shape = (
            "highpass=f=500,lowpass=f=5000,"
            f"afade=t=in:d={EFFECT_SECONDS / 2}:curve=qsin,"
            f"afade=t=out:st={EFFECT_SECONDS / 2}:d={EFFECT_SECONDS / 2}:curve=qsin,volume=0.35"
        )
        self._ffmpeg(
            ["-f", "lavfi", "-i", noise, "-af", shape, "-ac", "2", str(target)],
            "Não foi possível criar o efeito de passagem.",
            88,
            88,
            1,
        )
        return target

    def _audio_graph(self, first_input: int) -> tuple[list[str], str, bool]:
        """Entradas, filtros e se há algum som. Sem nenhum, a faixa sai em silêncio."""
        data = self.data
        total = data.frames * SAMPLES_PER_FRAME
        layout = f"aformat=sample_fmts=fltp:sample_rates={SAMPLE_RATE}:channel_layouts=stereo"
        inputs: list[str] = []
        steps = [f"anullsrc=r={SAMPLE_RATE}:cl=stereo,atrim=end_sample={total}[silence]"]
        tracks = ["[silence]"]
        number = first_input

        elapsed = 0
        for index, scene in enumerate(data.scenes, start=1):
            if clip := self._clip_audio(index, scene):
                inputs += ["-i", str(clip)]
                delay = f"adelay={elapsed * SAMPLES_PER_FRAME}S:all=1"
                steps.append(f"[{number}:a]{layout},{delay}[clip{index}]")
                tracks.append(f"[clip{index}]")
                number += 1
            elapsed += scene.frames

        if data.effects and any(scene.transition != "cut" for scene in data.scenes[1:]):
            whoosh = self._whoosh()
            elapsed, starts = 0, []
            for index, scene in enumerate(data.scenes, start=1):
                if index > 1 and scene.transition != "cut":
                    # Começa um pouco antes da troca de cena.
                    starts.append(max(elapsed / FPS - 0.1, 0))
                elapsed += scene.frames
            for order, start in enumerate(starts):
                inputs += ["-i", str(whoosh)]
                delay = f"adelay={round(start * SAMPLE_RATE)}S:all=1"
                steps.append(f"[{number}:a]{layout},{delay}[effect{order}]")
                tracks.append(f"[effect{order}]")
                number += 1

        if data.narration:
            source = data.narration
            inputs += ffmpeg.source_args(source.path, source.content_type)
            level = "loudnorm=I=-16:TP=-1.5:LRA=7," if data.narration_is_voice else ""
            chain = f"[{number}:a:0]{level}{layout},volume={data.narration_volume:.2f}"
            if data.soundtrack:
                steps.append(f"{chain},asplit[voice][key]")
            else:
                steps.append(f"{chain}[voice]")
            tracks.append("[voice]")
            number += 1

        if data.soundtrack:
            source = data.soundtrack
            inputs += ["-stream_loop", "-1", *ffmpeg.source_args(source.path, source.content_type)]
            seconds = data.frames / FPS
            fade = min(MUSIC_FADE_SECONDS, seconds / 4)
            chain = (
                f"[{number}:a:0]{layout},atrim=end_sample={total},"
                f"volume={data.soundtrack_volume:.2f},"
                f"afade=t=out:st={seconds - fade:.3f}:d={fade:.3f}"
            )
            if data.narration:
                # A trilha abaixa sozinha enquanto há voz.
                steps.append(f"{chain}[music]")
                steps.append("[key]apad[keypad]")
                steps.append(
                    "[music][keypad]sidechaincompress="
                    "threshold=0.02:ratio=6:attack=30:release=500[ducked]"
                )
                tracks.append("[ducked]")
            else:
                steps.append(f"{chain}[music]")
                tracks.append("[music]")

        mix = f"amix=inputs={len(tracks)}:duration=first:normalize=0"
        steps.append(f"{''.join(tracks)}{mix},alimiter=limit=0.95:level=0[sound]")
        return inputs, ";".join(steps), len(tracks) > 1

    def _join(self, scenes: list[Path]) -> tuple[Path, bool]:
        listing = self.folder / "cenas.txt"
        listing.write_text("".join(f"file '{path.name}'\n" for path in scenes))
        audio_inputs, graph, has_sound = self._audio_graph(first_input=1)
        target = self.folder / "video.mp4"
        args = ["-f", "concat", "-i", str(listing), *audio_inputs, "-filter_complex", graph]
        args += ["-map", "0:v", "-map", "[sound]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k"]
        # Sem os metadados das mídias de origem, que podem trazer localização.
        args += ["-map_metadata", "-1", "-movflags", "+faststart", str(target)]
        self._ffmpeg(args, "Não foi possível juntar as cenas e o áudio.", 90, 94, self.data.frames)
        return target, has_sound

    def _verify(self, path: Path, has_sound: bool) -> RenderResult:
        """Decodifica o arquivo inteiro e confere imagem, som, duração e tamanho."""
        source = ["-xerror", "-i", str(path)]
        failure = "O arquivo gerado não passou na verificação."
        frames = self.data.frames
        video = self._ffmpeg([*source, "-map", "0:v:0", "-f", "null", "-"], failure, 94, 98, frames)
        audio = self._ffmpeg([*source, "-map", "0:a:0", "-f", "null", "-"], failure, 98, 99, frames)
        sample = self.folder / "amostra.png"
        self._ffmpeg([*source, "-frames:v", "1", str(sample)], failure, 99, 99, 1)
        with Image.open(sample) as image:
            size = image.size
        drawn = int(video["frame"])
        audio_ms = int(audio["out_time_us"]) // 1000
        expected_ms = frames * 1000 // FPS
        wanted = (self.profile.width, self.profile.height)
        if drawn != frames or size != wanted or abs(audio_ms - expected_ms) > 100:
            raise RenderError(
                failure,
                f"quadros {drawn} de {frames}; tamanho {size} de {wanted};"
                f" áudio {audio_ms} ms de {expected_ms} ms",
            )
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        return RenderResult(path.stat().st_size, digest, *size, expected_ms, has_sound)

    def render(self) -> tuple[Path, RenderResult]:
        numbers = range(1, len(self.data.scenes) + 1)
        self.on_progress(0)
        self._together([partial(self._body, index) for index in numbers])
        entering = [index for index in numbers if self._entry_frames(index)]
        self._together([partial(self._entry, index) for index in entering])
        parts = []
        for index in numbers:
            if index in entering:
                parts.append(self.folder / f"entrada{index}.mp4")
            parts.append(self.folder / f"cena{index}.mp4")
        joined, has_sound = self._join(parts)
        return joined, self._verify(joined, has_sound)


def render(
    data: RenderInput,
    profile: Profile,
    folder: Path,
    on_progress: Callable[[int], None],
    parallel: int = 1,
) -> tuple[Path, RenderResult]:
    """folder recebe os arquivos temporários e o resultado; quem chama a apaga depois.

    parallel é quantas cenas são montadas ao mesmo tempo. O resultado não depende dele.
    """
    return _Renderer(data, profile, folder, on_progress, parallel).render()
