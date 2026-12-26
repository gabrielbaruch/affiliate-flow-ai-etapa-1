import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.modules.auth.passwords import MAX_PASSWORD_LENGTH


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class AdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
