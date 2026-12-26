"""Porta de saída: só abre caminho para os endereços das redes."""

import asyncio

import pytest

from app import gateway


@pytest.mark.parametrize(
    ("line", "allowed"),
    [
        (b"CONNECT graph.facebook.com:443 HTTP/1.1", True),
        (b"CONNECT OPEN.tiktokapis.com:443 HTTP/1.1", True),
        (b"CONNECT rupload.facebook.com:443 HTTP/1.1", True),
        (b"CONNECT open-upload.tiktokapis.com:443 HTTP/1.1", True),
        (b"CONNECT upload.us.tiktokapis.com:443 HTTP/1.1", True),
        (b"CONNECT eviltiktokapis.com:443 HTTP/1.1", False),
        (b"CONNECT .tiktokapis.com:443 HTTP/1.1", False),
        (b"CONNECT evil.example\x00.tiktokapis.com:443 HTTP/1.1", False),
        (b"CONNECT \xe9.tiktokapis.com:443 HTTP/1.1", False),
        (b"CONNECT open.tiktokapis.com:22 HTTP/1.1", False),
        (b"CONNECT graph.facebook.com:80 HTTP/1.1", False),
        (b"CONNECT graph.facebook.com.evil.example:443 HTTP/1.1", False),
        (b"CONNECT evil.example:443 HTTP/1.1", False),
        (b"CONNECT postgres:5432 HTTP/1.1", False),
        (b"CONNECT 169.254.169.254:443 HTTP/1.1", False),
        (b"CONNECT graph.facebook.com HTTP/1.1", False),
        (b"CONNECT graph.facebook.com:\xb2 HTTP/1.1", False),
        (b"GET http://graph.facebook.com/ HTTP/1.1", False),
        (b"", False),
    ],
)
def test_only_the_listed_targets(line, allowed):
    assert (gateway.target_of(line) is not None) is allowed


def test_carries_bytes_both_ways_and_refuses_the_rest(monkeypatch):
    async def scenario():
        async def echo(reader, writer):
            writer.write((await reader.read(100)).upper())
            await writer.drain()
            writer.close()

        far = await asyncio.start_server(echo, "127.0.0.1", 0)
        port = far.sockets[0].getsockname()[1]
        monkeypatch.setattr(gateway, "is_allowed", lambda host, _: host == "127.0.0.1")
        near = await gateway.serve("127.0.0.1", 0)
        address = near.sockets[0].getsockname()

        async def talk(first, then=b""):
            reader, writer = await asyncio.open_connection(*address)
            writer.write(first + b"\r\n\r\n")
            head = await reader.readuntil(b"\r\n\r\n")
            if then:
                writer.write(then)
            rest = await reader.read()
            writer.close()
            return head.split(b" ")[1], rest

        async with far, near:
            assert await talk(f"CONNECT 127.0.0.1:{port} HTTP/1.1".encode(), b"oi") == (
                b"200",
                b"OI",
            )
            assert await talk(b"CONNECT evil.example:443 HTTP/1.1") == (b"403", b"")
            assert await talk(b"CONNECT 127.0.0.1:9 HTTP/1.1") == (b"502", b"")
            assert await talk(b"GET /saude HTTP/1.1") == (b"200", b"ok")

    asyncio.run(asyncio.wait_for(scenario(), 20))
