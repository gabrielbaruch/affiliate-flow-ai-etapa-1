import hashlib
import ipaddress
import uuid

from redis import Redis

from app.core.config import Settings


class TooManyAttemptsError(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after


def _network(ip: str) -> str:
    """Em IPv6, um único cliente costuma controlar um bloco /64 inteiro."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6 and address.ipv4_mapped is None:
        return str(ipaddress.ip_network((address, 64), strict=False))
    return ip


def _keys(email: str, ip: str) -> tuple[str, str]:
    email_digest = hashlib.sha256(email.encode()).hexdigest()
    return f"login:email:{email_digest}", f"login:ip:{_network(ip)}"


def _count(redis: Redis, settings: Settings, key: str, limit: int) -> None:
    with redis.pipeline(transaction=True) as pipe:
        pipe.set(key, 0, ex=settings.login_window_seconds, nx=True)
        pipe.incr(key)
        pipe.ttl(key)
        _, count, ttl = pipe.execute()
    if count > limit:
        raise TooManyAttemptsError(retry_after=max(ttl, 1))


def register_attempt(redis: Redis, settings: Settings, email: str, ip: str) -> None:
    """Conta a tentativa antes de verificar a senha, para que chamadas paralelas não burlem."""
    email_key, ip_key = _keys(email, ip)
    limits = (
        (email_key, settings.login_max_attempts_per_email),
        (ip_key, settings.login_max_attempts_per_ip),
    )
    for key, limit in limits:
        _count(redis, settings, key, limit)


def clear_attempts(redis: Redis, email: str, ip: str) -> None:
    redis.delete(*_keys(email, ip))


def register_code_attempt(redis: Redis, settings: Settings, admin_id: uuid.UUID) -> None:
    """Soma os códigos de todos os logins: abrir outro desafio não dá novas chances."""
    limit = settings.login_max_attempts_per_email * 2
    _count(redis, settings, f"login:codigo:{admin_id}", limit)


def register_confirmation(redis: Redis, settings: Settings, admin_id: uuid.UUID) -> None:
    """Senha pedida de novo dentro do painel, para mudar a segurança da conta."""
    limit = settings.login_max_attempts_per_email
    _count(redis, settings, f"login:confirmacao:{admin_id}", limit)


def clear_codes(redis: Redis, admin_id: uuid.UUID) -> None:
    redis.delete(f"login:codigo:{admin_id}", f"login:confirmacao:{admin_id}")
