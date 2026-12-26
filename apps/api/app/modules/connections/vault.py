"""Cifra dos acessos às redes. A chave fica no .env: só o banco não basta para lê-los."""

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

VERSION = "v1."
NONCE_BYTES = 12
KEY_HEX_LENGTH = 64


class VaultError(Exception):
    """Falta a chave, ou ela não é a que cifrou o valor."""


def _cipher() -> AESGCM:
    text = get_settings().connections_key.get_secret_value()
    try:
        key = bytes.fromhex(text)
    except ValueError as exc:
        raise VaultError from exc
    if len(text) != KEY_HEX_LENGTH or len(key) * 2 != KEY_HEX_LENGTH:
        raise VaultError
    return AESGCM(key)


def key_is_valid() -> bool:
    try:
        _cipher()
    except VaultError:
        return False
    return True


def encrypt(value: str, purpose: str) -> str:
    """`purpose` prende o valor ao seu lugar: copiado para outra linha, ele não abre."""
    nonce = os.urandom(NONCE_BYTES)
    data = nonce + _cipher().encrypt(nonce, value.encode(), purpose.encode())
    return VERSION + base64.urlsafe_b64encode(data).decode()


def decrypt(value: str, purpose: str) -> str:
    try:
        data = base64.urlsafe_b64decode(value.removeprefix(VERSION))
        return _cipher().decrypt(data[:NONCE_BYTES], data[NONCE_BYTES:], purpose.encode()).decode()
    except (InvalidTag, ValueError) as exc:
        raise VaultError from exc
