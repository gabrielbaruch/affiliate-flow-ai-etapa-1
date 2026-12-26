"""Porta de saída: o único caminho da pilha até as redes sociais, e só até elas.

Repassa conexões HTTPS já cifradas (método CONNECT). Não vê o conteúdo e não guarda segredos.
Usa só a biblioteca padrão e roda com `python -m app.gateway`.
"""

import asyncio
import contextlib
import logging
import re

logger = logging.getLogger("saida")
HOSTS = {"graph.facebook.com", "rupload.facebook.com"}
# A TikTok escolhe o servidor de envio a cada vídeo, sempre dentro do domínio dela.
DOMAIN = re.compile(r"([a-z0-9-]{1,63}\.)+tiktokapis\.com")
PORT = 8002
MAX_HEADER_BYTES = 8 * 1024
HANDSHAKE_SECONDS = 15
MAX_SECONDS = 3600
MAX_CONNECTIONS = 20


def is_allowed(host: str, port: int) -> bool:
    return port == 443 and (host in HOSTS or DOMAIN.fullmatch(host) is not None)


def target_of(line: bytes) -> tuple[str, int] | None:
    """ "CONNECT host:443 HTTP/1.1" → destino, só quando está na lista."""
    parts = line.decode("latin-1").split()
    if len(parts) != 3 or parts[0] != "CONNECT":
        return None
    host, _, port = parts[1].rpartition(":")
    target = (host.lower(), int(port)) if port.isascii() and port.isdigit() else None
    return target if target and is_allowed(*target) else None


async def _copy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while data := await reader.read(64 * 1024):
        writer.write(data)
        await writer.drain()
    if writer.can_write_eof():
        writer.write_eof()


async def _serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    async with asyncio.timeout(HANDSHAKE_SECONDS):
        head = await reader.readuntil(b"\r\n\r\n")
    line = head.split(b"\r\n", 1)[0]
    if line.startswith(b"GET /saude "):
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
        return await writer.drain()
    target = target_of(line)
    if target is None:
        logger.warning("saida_recusada")
        writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        return await writer.drain()
    try:
        async with asyncio.timeout(HANDSHAKE_SECONDS):
            far_reader, far_writer = await asyncio.open_connection(*target)
    except (OSError, TimeoutError):
        logger.warning("saida_sem_conexao destino=%s", target[0])
        writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        return await writer.drain()
    try:
        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await writer.drain()
        async with asyncio.timeout(MAX_SECONDS):
            await asyncio.gather(_copy(reader, far_writer), _copy(far_reader, writer))
    finally:
        far_writer.close()


async def serve(host: str = "0.0.0.0", port: int = PORT) -> asyncio.Server:  # noqa: S104
    slots = asyncio.Semaphore(MAX_CONNECTIONS)

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        failures = (OSError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError)
        async with slots:
            with contextlib.suppress(*failures):
                await _serve(reader, writer)
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()

    return await asyncio.start_server(handle, host, port, limit=MAX_HEADER_BYTES)


async def main() -> None:
    logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(name)s %(message)s")
    server = await serve()
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
