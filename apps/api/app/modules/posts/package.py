"""Pacote para publicação manual: um ZIP com uma pasta por rascunho aprovado."""

import hashlib
import re
import tempfile
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from sqlalchemy.orm import Session

from app.core.clock import local_date, today
from app.core.errors import ConflictError, NotFoundError
from app.core.types import fold
from app.modules.content.brief import PLATFORM_NAMES
from app.modules.posts.networks import NETWORKS, Network
from app.modules.posts.schemas import PostStatus
from app.modules.posts.service import PostState, get_state
from app.modules.video.jobs import job_path, subtitles

CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class Package:
    file: BinaryIO
    size: int
    filename: str

    def chunks(self) -> Iterator[bytes]:
        with self.file as source:
            while chunk := source.read(CHUNK_BYTES):
                yield chunk


def _slug(text: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", fold(text)))[:60].strip("-") or "rascunho"


def _instructions(state: PostState, has_subtitles: bool) -> str:
    post = state.post
    rules = NETWORKS[Network(post.network)]
    approved_on = local_date(post.approved_at)
    credits = dict.fromkeys(m["attribution"] for m in post.video_job.media if m["attribution"])
    files = [
        "video.mp4: vídeo vertical pronto para envio",
        "legenda.txt: legenda e hashtags, para copiar e colar",
        "link-de-afiliado.txt: o link deste produto",
    ]
    if has_subtitles:
        files.append("legendas.srt: legendas do vídeo; elas já aparecem na imagem")
    steps = [
        *rules.steps,
        "Coloque o link no seu perfil ou na sua página de ofertas."
        " Diga que é link de afiliado onde ele aparecer.",
        "Confira preço e disponibilidade no anúncio antes de publicar.",
    ]
    if credits:
        steps.insert(2, "Inclua os créditos abaixo na publicação.")
    lines = [
        f"{rules.label}: {post.title}",
        "",
        f"Produto: {post.product.name} ({PLATFORM_NAMES[post.product.platform]})",
        f"Versão {post.revision}, aprovada em {approved_on:%d/%m/%Y}",
        "",
        "Este sistema não publica, não agenda e não envia nada. A publicação é feita por você.",
        "",
        "ARQUIVOS",
        *(f"- {item}" for item in files),
        "",
        "COMO PUBLICAR",
        *(f"{number}. {step}" for number, step in enumerate(steps, start=1)),
    ]
    if credits:
        lines += ["", "CRÉDITOS", *(f"- {credit}" for credit in credits)]
    if state.warnings:
        lines += ["", "ATENÇÃO", *(f"- {warning}" for warning in state.warnings)]
    return "\n".join(lines) + "\n"


def _add_video(archive: ZipFile, name: str, source: Path, sha256: str) -> None:
    digest = hashlib.sha256()
    with source.open("rb") as video, archive.open(name, "w", force_zip64=True) as target:
        while chunk := video.read(CHUNK_BYTES):
            digest.update(chunk)
            target.write(chunk)
    if digest.hexdigest() != sha256:
        raise ConflictError("O arquivo do vídeo foi alterado ou está danificado. Exporte de novo.")


def _approved(db: Session, post_id: uuid.UUID) -> PostState:
    state = get_state(db, post_id)
    post = state.post
    if post.deleted_at is not None:
        raise NotFoundError("Rascunho não encontrado.")
    if post.status != PostStatus.APPROVED:
        raise ConflictError(f"“{post.title}” ainda não foi aprovado.")
    if state.problems:
        raise ConflictError(f"“{post.title}”: {' '.join(state.problems)}")
    return state


def build_package(db: Session, post_ids: list[uuid.UUID]) -> Package:
    states = [_approved(db, post_id) for post_id in dict.fromkeys(post_ids)]
    # Arquivo sem nome: o sistema operacional o apaga ao fechar, mesmo em uma queda.
    output = tempfile.TemporaryFile()  # noqa: SIM115
    try:
        # O MP4 já é compactado; comprimir de novo só gastaria tempo.
        with ZipFile(output, "w", ZIP_STORED) as archive:
            for state in states:
                post = state.post
                folder = f"{post.network}/{_slug(post.title)}-{post.id.hex[:6]}"

                def write(name: str, text: str, folder: str = folder) -> None:
                    archive.writestr(f"{folder}/{name}", text, ZIP_DEFLATED)

                srt = subtitles(db, post.video_job_id)
                write("leia-me.txt", _instructions(state, bool(srt.strip())))
                write("legenda.txt", state.text + "\n")
                write("link-de-afiliado.txt", post.link.url + "\n")
                if srt.strip():
                    write("legendas.srt", srt)
                video = post.video_job
                _add_video(archive, f"{folder}/video.mp4", job_path(video.id), video.sha256)
        size = output.tell()
        output.seek(0)
    except OSError as exc:
        output.close()
        raise ConflictError(
            "Não foi possível montar o pacote. Confira o espaço em disco e tente de novo."
        ) from exc
    except Exception:
        output.close()
        raise
    if len(states) == 1:
        post = states[0].post
        filename = f"{post.network}-{_slug(post.title)}-v{post.revision}.zip"
    else:
        filename = f"publicacoes-{today():%Y-%m-%d}.zip"
    return Package(output, size, filename)
