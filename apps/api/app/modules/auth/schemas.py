import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints

from app.modules.auth.passwords import MAX_PASSWORD_LENGTH


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class LoginStarted(BaseModel):
    """A senha está certa; falta o código do aplicativo."""

    two_factor_required: bool = True


Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=40)]


class CodeRequest(BaseModel):
    code: Code


class PasswordConfirmation(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class FullConfirmation(PasswordConfirmation, CodeRequest):
    pass


class TwoFactorStatus(BaseModel):
    enabled: bool
    enabled_at: datetime | None
    recovery_left: int
    # Por que não dá para ativar.
    unavailable_reason: str | None


class TwoFactorSetup(BaseModel):
    secret: str
    qr_code: str


class RecoveryCodes(BaseModel):
    codes: list[str]


class AdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
