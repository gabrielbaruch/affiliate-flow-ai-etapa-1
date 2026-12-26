import threading
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

# Cada verificação ocupa 64 MB. Sem limite, muitos logins juntos esgotariam a memória da VPS.
_slots = threading.BoundedSemaphore(4)
_hasher = PasswordHasher()  # Argon2id com os parâmetros da RFC 9106 (perfil de baixa memória).


class WeakPasswordError(ValueError):
    pass


def hash_password(password: str) -> str:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise WeakPasswordError(
            f"A senha precisa ter de {MIN_PASSWORD_LENGTH} a {MAX_PASSWORD_LENGTH} caracteres."
        )
    if len(set(password)) < 5:
        raise WeakPasswordError("A senha repete poucos caracteres; escolha outra.")
    with _slots:
        return _hasher.hash(password)


@lru_cache
def _dummy_hash() -> str:
    return _hasher.hash("senha-inexistente-usada-so-para-igualar-o-tempo")


def verify_password(password_hash: str | None, password: str) -> bool:
    """Sempre executa o Argon2, mesmo sem usuário, para não revelar se o e-mail existe."""
    try:
        expected = password_hash or _dummy_hash()
        with _slots:
            matches = _hasher.verify(expected, password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and password_hash is not None


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)
