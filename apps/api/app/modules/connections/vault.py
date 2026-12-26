"""Cifra dos acessos às redes, com a chave CONNECTIONS_KEY."""

from app.core.config import get_settings
from app.core.vault import Vault, VaultError

__all__ = ["VaultError", "decrypt", "encrypt", "key_is_valid"]

_vault = Vault(lambda: get_settings().connections_key)
encrypt, decrypt, key_is_valid = _vault.encrypt, _vault.decrypt, _vault.key_is_valid
