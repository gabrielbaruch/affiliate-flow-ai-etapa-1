"""Códigos do aplicativo autenticador (RFC 6238) e códigos de recuperação."""

import base64
import hashlib
import io
import re
import secrets
import time
import urllib.parse

import segno
from cryptography.hazmat.primitives.constant_time import bytes_eq
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.hotp import HOTP

ISSUER = "Affiliate Flow AI"
STEP_SECONDS = 30
DIGITS = 6
SECRET_BYTES = 20
RECOVERY_CODES = 10
CODE = re.compile(r"[0-9]{6}")
RECOVERY = re.compile(r"[A-Z2-7]{16}")


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(SECRET_BYTES)).decode()


def _code_at(secret: str, step: int) -> bytes:
    # SHA-1 é o que os aplicativos aceitam; aqui ele só entra no HMAC, onde continua seguro.
    return HOTP(base64.b32decode(secret), DIGITS, SHA1()).generate(step)  # noqa: S303


def matching_step(secret: str, code: str) -> int | None:
    """O intervalo de 30 segundos a que o código pertence: o atual, o anterior ou o seguinte."""
    now = int(time.time()) // STEP_SECONDS
    found = None
    for step in (now - 1, now, now + 1):
        if bytes_eq(_code_at(secret, step), code.encode()):
            found = step
    return found


def normalize(code: str) -> str:
    return re.sub(r"[\s-]", "", code).upper()


def new_recovery_codes() -> list[str]:
    """80 bits cada: o resumo guardado no banco não permite descobri-los por tentativa."""
    raw = [base64.b32encode(secrets.token_bytes(10)).decode() for _ in range(RECOVERY_CODES)]
    return ["-".join(re.findall(".{4}", code)) for code in raw]


def recovery_hash(code: str) -> str:
    return hashlib.sha256(normalize(code).encode()).hexdigest()


def qr_code(secret: str, email: str) -> str:
    """Imagem para o aplicativo ler. É desenhada aqui: a chave não passa por outro site."""
    label = urllib.parse.quote(f"{ISSUER}:{email}", safe=":")
    query = urllib.parse.urlencode(
        {"secret": secret, "issuer": ISSUER}, quote_via=urllib.parse.quote
    )
    image = io.BytesIO()
    segno.make(f"otpauth://totp/{label}?{query}", error="m").save(
        image, kind="svg", scale=5, border=4, light="#fff"
    )
    return "data:image/svg+xml;base64," + base64.b64encode(image.getvalue()).decode()
