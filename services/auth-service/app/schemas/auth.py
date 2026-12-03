import re
import uuid
from typing import Annotated

from pydantic import (
    AfterValidator, BaseModel, ConfigDict, EmailStr, Field,
    StringConstraints, field_validator, model_validator,
)

Email = Annotated[EmailStr, AfterValidator(lambda v: v.lower())]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=50)]


def _strong(v: str) -> str:
    checks = [
        (r"[a-z]", "a lowercase letter"), (r"[A-Z]", "an uppercase letter"),
        (r"\d", "a digit"), (r"[^\w\s]", "a special character"),
    ]
    missing = [msg for pat, msg in checks if not re.search(pat, v)]
    if missing:
        raise ValueError("password must contain " + ", ".join(missing))
    return v


class _PasswordPair(BaseModel):
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        return _strong(v)

    @model_validator(mode="after")
    def match(self) -> "_PasswordPair":
        if self.password != self.confirm_password:
            raise ValueError("passwords do not match")
        return self


class RegisterRequest(_PasswordPair):
    first_name: Name
    last_name: Name
    email: Email

    @field_validator("first_name", "last_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        if not re.fullmatch(r"[A-Za-z][A-Za-z '\-]*", v):
            raise ValueError("only letters, spaces, hyphens and apostrophes allowed")
        return v[0].upper() + v[1:]


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class EmailRequest(BaseModel):
    email: Email


class ResetPasswordRequest(_PasswordPair):
    token: str = Field(min_length=20, max_length=200)


class MessageResponse(BaseModel):
    message: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    first_name: str
    last_name: str
    email: str