from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

# Cada uso do Redis fica em um banco lógico próprio.
REDIS_DB_APP = 0
REDIS_DB_BROKER = 1
REDIS_DB_RESULTS = 2
MIN_SECRET_LENGTH = 24


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["local", "test", "production"] = "local"
    log_level: str = "INFO"

    db_host: str
    db_port: int = 5432
    db_name: str
    db_user: str
    db_password: SecretStr

    redis_host: str
    redis_port: int = 6379
    redis_password: SecretStr

    allowed_origins: str = "http://localhost:3000"
    allowed_hosts: str = "localhost,127.0.0.1,api"

    # Vídeos gerados: o worker grava e a API lê. É um volume do Docker.
    video_dir: Path = Path("/srv/videos")

    # Cenas de um vídeo montadas ao mesmo tempo. Zero escolhe pelo número de núcleos.
    render_parallel: int = Field(default=0, ge=0, le=8)

    # Serviço local de narração. Vazio desliga a voz; o resto continua funcionando.
    voice_url: str = ""

    # Cifra a chave do aplicativo autenticador. Vazia, a verificação em duas etapas não liga.
    totp_encryption_key: SecretStr = SecretStr("")

    # Conexões com redes sociais. Sem os dados do aplicativo de uma rede, ela fica desligada.
    # 64 caracteres hexadecimais. Cifra os acessos; não fica no banco nem no backup.
    connections_key: SecretStr = SecretStr("")
    meta_app_id: str = ""
    meta_app_secret: SecretStr = SecretStr("")
    # Só para aplicativos com "Login do Facebook para Empresas".
    meta_login_config_id: str = ""
    tiktok_client_key: str = ""
    tiktok_client_secret: SecretStr = SecretStr("")
    # Só depois de a TikTok aprovar o aplicativo: pede a permissão de publicação direta.
    tiktok_direct_post: bool = False
    # Porta de saída para as redes (app/gateway.py). Vazio usa a conexão direta.
    egress_proxy: str = ""

    cookie_secure: bool = False
    session_idle_minutes: int = Field(default=60, ge=1)
    session_absolute_hours: int = Field(default=12, ge=1)

    login_max_attempts_per_email: int = Field(default=5, ge=1)
    login_max_attempts_per_ip: int = Field(default=20, ge=1)
    login_window_seconds: int = Field(default=900, ge=1)

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        if self.app_env == "production":
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE precisa ser true quando APP_ENV=production")
            if not self.origin_list or any(
                not origin.startswith("https://") for origin in self.origin_list
            ):
                raise ValueError("ALLOWED_ORIGINS precisa usar https:// em producao")
            for name in ("db_password", "redis_password"):
                if len(getattr(self, name).get_secret_value()) < MIN_SECRET_LENGTH:
                    raise ValueError(f"{name.upper()} precisa de {MIN_SECRET_LENGTH} caracteres")
        if "*" in self.allowed_hosts or "*" in self.allowed_origins:
            raise ValueError("ALLOWED_HOSTS e ALLOWED_ORIGINS nao aceitam curinga")
        return self

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )

    def redis_url(self, db: int) -> str:
        password = quote(self.redis_password.get_secret_value(), safe="")
        return f"redis://:{password}@{self.redis_host}:{self.redis_port}/{db}"

    @property
    def origin_list(self) -> list[str]:
        return _split_csv(self.allowed_origins)

    @property
    def host_list(self) -> list[str]:
        return _split_csv(self.allowed_hosts)


@lru_cache
def get_settings() -> Settings:
    return Settings()
