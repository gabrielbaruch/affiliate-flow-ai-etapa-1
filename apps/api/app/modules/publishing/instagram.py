"""Reels pela API oficial: cria o item, envia o arquivo, espera processar e só então publica.

Fontes e o que falta confirmar com conta real: docs/etapa-9f-publicacao.md.
"""

import re
from typing import BinaryIO

from app.modules.connections import client, meta
from app.modules.connections.base import Tokens
from app.modules.connections.client import PlatformError, RefusedError
from app.modules.publishing.base import Item, Progress, Started

RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{meta.VERSION}"
ERROR_CODE = re.compile(r"\b2207\d{3}\b")
_signed = meta.Instagram().signed


class InstagramPublisher:
    modes = {"direct": "instagram_content_publish"}
    upload_publishes = False
    max_bytes = 300 * 1024 * 1024
    min_seconds = 3
    max_seconds = 15 * 60

    def start(self, account_id: str, tokens: Tokens, item: Item) -> Started:
        signed = _signed(tokens.access)
        limit = meta.call(
            "GET",
            f"/{account_id}/content_publishing_limit",
            signed | {"fields": "quota_usage,config"},
        )
        for usage in limit.get("data", []):
            total = usage.get("config", {}).get("quota_total")
            if total and usage.get("quota_usage", 0) >= total:
                raise RefusedError(
                    f"A conta chegou ao limite do Instagram: {int(total)} publicações por API"
                    " em 24 horas."
                )
        container = meta.call(
            "POST",
            f"/{account_id}/media",
            signed
            | {
                "media_type": "REELS",
                "upload_type": "resumable",
                "caption": item.text,
                "share_to_feed": str(item.options.share_to_feed).lower(),
            },
        )
        return Started(str(container["id"]))

    def upload(self, started: Started, tokens: Tokens, item: Item, content: BinaryIO) -> None:
        status, reply = client.upload(
            "POST",
            f"{RUPLOAD}/{started.remote_id}",
            content,
            {
                "Authorization": f"OAuth {tokens.access}",
                "offset": "0",
                "file_size": str(item.size),
                "Content-Length": str(item.size),
                "Content-Type": "application/octet-stream",
            },
        )
        if status != 200 or reply.get("success") is False:
            raise RefusedError("O Instagram recusou o arquivo do vídeo.")

    def follow(self, remote_id: str, tokens: Tokens) -> Progress:
        data = meta.call(
            "GET", f"/{remote_id}", _signed(tokens.access) | {"fields": "status_code,status"}
        )
        match data["status_code"]:
            case "FINISHED":
                return Progress("ready")
            case "PUBLISHED":
                return Progress("published")
            case "IN_PROGRESS":
                return Progress("working")
            case "EXPIRED":
                return Progress("failed", "O Instagram descartou o vídeo sem publicar.")
            case "ERROR":
                code = ERROR_CODE.search(str(data.get("status")))
                detail = f" (código {code[0]})" if code else ""
                return Progress("failed", f"O Instagram não conseguiu processar o vídeo{detail}.")
        raise PlatformError("O Instagram respondeu de um jeito inesperado.")

    def release(self, account_id: str, tokens: Tokens, remote_id: str) -> str:
        reply = meta.call(
            "POST",
            f"/{account_id}/media_publish",
            _signed(tokens.access) | {"creation_id": remote_id},
        )
        return str(reply["id"])

    def permalink(self, media_id: str, tokens: Tokens) -> str | None:
        reply = meta.call("GET", f"/{media_id}", _signed(tokens.access) | {"fields": "permalink"})
        return reply.get("permalink")
