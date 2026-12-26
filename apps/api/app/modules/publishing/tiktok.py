"""TikTok: rascunho na caixa de entrada do aplicativo ou, só com aprovação, publicação direta.

Fontes e o que falta confirmar com conta real: docs/etapa-9f-publicacao.md.
"""

import re
from dataclasses import dataclass
from typing import BinaryIO

from app.modules.connections import client, tiktok
from app.modules.connections.base import Tokens, safe_code
from app.modules.connections.client import PlatformError, RefusedError
from app.modules.publishing.base import Item, Progress, Started

# O endereço de envio vem na resposta; só vale dentro do domínio da TikTok.
UPLOAD_URL = re.compile(r"https://([a-z0-9-]+\.)+tiktokapis\.com/")
MAX_SINGLE_CHUNK = 64 * 1024 * 1024
CHUNK = 32 * 1024 * 1024
PRIVATE = "SELF_ONLY"
PRIVACY_LABELS = {
    "PUBLIC_TO_EVERYONE": "Todos",
    "MUTUAL_FOLLOW_FRIENDS": "Amigos",
    "FOLLOWER_OF_CREATOR": "Seguidores",
    PRIVATE: "Só eu",
}


@dataclass(frozen=True)
class Creator:
    """O que a conta permite agora. A TikTok manda consultar antes de cada publicação."""

    name: str
    privacy_levels: tuple[str, ...]
    comment_allowed: bool
    duet_allowed: bool
    stitch_allowed: bool
    max_seconds: int


def _post(path: str, tokens: Tokens, body: dict) -> dict:
    status, reply = client.request(
        "POST", f"{tiktok.API}{path}", json_body=body, bearer=tokens.access
    )
    tiktok.check_reply(status, (reply.get("error") or {}).get("code"))
    return reply.get("data") or {}


def creator_info(tokens: Tokens) -> Creator:
    data = _post("/v2/post/publish/creator_info/query/", tokens, {})
    return Creator(
        name=str(data.get("creator_nickname") or data.get("creator_username") or "Conta do TikTok"),
        privacy_levels=tuple(map(str, data["privacy_level_options"])),
        comment_allowed=not data.get("comment_disabled"),
        duet_allowed=not data.get("duet_disabled"),
        stitch_allowed=not data.get("stitch_disabled"),
        max_seconds=int(data["max_video_post_duration_sec"]),
    )


def option_problem(creator: Creator, item: Item) -> str | None:
    options = item.options
    if options.privacy_level not in creator.privacy_levels:
        return "Escolha quem pode ver, entre as opções que a TikTok oferece para a conta."
    if options.branded and options.privacy_level == PRIVATE:
        return "Conteúdo de parceria não pode ser visível só para você."
    if (
        (options.allow_comment and not creator.comment_allowed)
        or (options.allow_duet and not creator.duet_allowed)
        or (options.allow_stitch and not creator.stitch_allowed)
    ):
        return "A conta não permite uma das interações escolhidas."
    if item.duration_ms > creator.max_seconds * 1000:
        return f"A conta aceita vídeos de até {creator.max_seconds} segundos."
    return None


def _chunks(size: int) -> tuple[int, int]:
    """Tamanho e quantidade das partes. A última leva a sobra."""
    return (size, 1) if size <= MAX_SINGLE_CHUNK else (CHUNK, size // CHUNK)


class _Part:
    """Uma parte do arquivo, lida como se fosse um arquivo inteiro."""

    def __init__(self, content: BinaryIO, length: int) -> None:
        self._content, self._left = content, length

    def read(self, size: int = -1) -> bytes:
        data = self._content.read(self._left if size < 0 else min(size, self._left))
        self._left -= len(data)
        return data


class TikTokPublisher:
    modes = {"draft": "video.upload", "direct": tiktok.DIRECT_SCOPE}
    upload_publishes = True
    max_bytes = 4 * 1024 * 1024 * 1024
    min_seconds = 3
    max_seconds = 10 * 60

    def start(self, account_id: str, tokens: Tokens, item: Item) -> Started:
        size, count = _chunks(item.size)
        body = {
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": item.size,
                "chunk_size": size,
                "total_chunk_count": count,
            }
        }
        path = "/v2/post/publish/inbox/video/init/"
        if item.mode == "direct":
            if problem := option_problem(creator_info(tokens), item):
                raise RefusedError(problem)
            path = "/v2/post/publish/video/init/"
            options = item.options
            body["post_info"] = {
                "title": item.text,
                "privacy_level": options.privacy_level,
                "disable_comment": not options.allow_comment,
                "disable_duet": not options.allow_duet,
                "disable_stitch": not options.allow_stitch,
                "brand_organic_toggle": options.own_brand,
                "brand_content_toggle": options.branded,
            }
        data = _post(path, tokens, body)
        if not UPLOAD_URL.match(data["upload_url"]):
            raise PlatformError("A TikTok devolveu um endereço de envio desconhecido.")
        return Started(str(data["publish_id"]), data["upload_url"])

    def upload(self, started: Started, tokens: Tokens, item: Item, content: BinaryIO) -> None:
        size, count = _chunks(item.size)
        for index in range(count):
            first, last = index * size, index == count - 1
            length = item.size - first if last else size
            try:
                # O endereço já traz a autorização: o acesso da conta não vai junto.
                status, _ = client.upload(
                    "PUT",
                    started.upload_url,
                    _Part(content, length),
                    {
                        "Content-Type": "video/mp4",
                        "Content-Length": str(length),
                        "Content-Range": f"bytes {first}-{first + length - 1}/{item.size}",
                    },
                )
            except PlatformError as exc:
                if last:
                    raise
                # Arquivo incompleto não vira publicação nem rascunho.
                raise RefusedError(str(exc)) from exc
            if not 200 <= status < 300:
                raise RefusedError("A TikTok recusou o arquivo do vídeo.")

    def follow(self, remote_id: str, tokens: Tokens) -> Progress:
        data = _post("/v2/post/publish/status/fetch/", tokens, {"publish_id": remote_id})
        match data["status"]:
            case "PROCESSING_UPLOAD" | "PROCESSING_DOWNLOAD":
                return Progress("working")
            case "SEND_TO_USER_INBOX":
                return Progress("inbox")
            case "PUBLISH_COMPLETE":
                # O nome do campo vem escrito assim na documentação da TikTok.
                ids = data.get("publicaly_available_post_id") or []
                return Progress("published", media_id=str(ids[0]) if ids else None)
            case "FAILED":
                reason = safe_code(data.get("fail_reason"))
                return Progress("failed", f"A TikTok não aceitou o vídeo (código {reason}).")
        raise PlatformError("A TikTok respondeu de um jeito inesperado.")

    def release(self, account_id: str, tokens: Tokens, remote_id: str) -> str:
        raise NotImplementedError

    def permalink(self, media_id: str, tokens: Tokens) -> str | None:
        return None
