import hashlib
import ipaddress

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


def register_attempt(redis: Redis, settings: Settings, email: str, ip: str) -> None:
    """Conta a tentativa antes de verificar a senha, para que chamadas paralelas não burlem."""
    email_key, ip_key = _keys(email, ip)
    limits = (
        (email_key, settings.login_max_attempts_per_email),
        (ip_key, settings.login_max_attempts_per_ip),
    )
    for key, limit in limits:
        with redis.pipeline(transaction=True) as pipe:
            pipe.set(key, 0, ex=settings.login_window_seconds, nx=True)
            pipe.incr(key)
            pipe.ttl(key)
            _, count, ttl = pipe.execute()
        if count > limit:
            raise TooManyAttemptsError(retry_after=max(ttl, 1))


def clear_attempts(redis: Redis, email: str, ip: str) -> None:
    redis.delete(*_keys(email, ip))
