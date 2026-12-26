"""Cifra do que não pode aparecer no banco. As chaves ficam no .env: só o banco não basta."""

import base64
import os
from collections.abc import Callable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import SecretStr

VERSION = "v1."
NONCE_BYTES = 12
KEY_HEX_LENGTH = 64


class VaultError(Exception):
    """Falta a chave, ou ela não é a que cifrou o valor."""


class Vault:
    def __init__(self, read_key: Callable[[], SecretStr]) -> None:
        self._read_key = read_key

    def _cipher(self) -> AESGCM:
        text = self._read_key().get_secret_value()
        try:
            key = bytes.fromhex(text)
        except ValueError as exc:
            raise VaultError from exc
        if len(text) != KEY_HEX_LENGTH or len(key) * 2 != KEY_HEX_LENGTH:
            raise VaultError
        return AESGCM(key)

    def key_is_valid(self) -> bool:
        try:
            self._cipher()
        except VaultError:
            return False
        return True

    def encrypt(self, value: str, purpose: str) -> str:
        """`purpose` prende o valor ao seu lugar: copiado para outra linha, ele não abre."""
        nonce = os.urandom(NONCE_BYTES)
        data = nonce + self._cipher().encrypt(nonce, value.encode(), purpose.encode())
        return VERSION + base64.urlsafe_b64encode(data).decode()

    def decrypt(self, value: str, purpose: str) -> str:
        try:
            data = base64.urlsafe_b64decode(value.removeprefix(VERSION))
            nonce, sealed = data[:NONCE_BYTES], data[NONCE_BYTES:]
            return self._cipher().decrypt(nonce, sealed, purpose.encode()).decode()
        except (InvalidTag, ValueError) as exc:
            raise VaultError from exc
