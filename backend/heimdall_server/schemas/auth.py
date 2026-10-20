from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Login = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.\-]+$"
    ),
]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
NewPassword = Annotated[str, Field(min_length=8, max_length=128)]


class AuthStatus(BaseModel):
    setup_required: bool


class RegisterRequest(BaseModel):
    login: Login
    full_name: FullName
    password: NewPassword


class LoginRequest(BaseModel):
    login: str = Field(max_length=50)
    password: str = Field(max_length=128)
    remember: bool = True


class ProfileUpdate(BaseModel):
    login: Login | None = None
    full_name: FullName | None = None


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: NewPassword


class TeacherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    login: str
    full_name: str
    is_admin: bool = False
    created_at: datetime


class AdminUpdate(BaseModel):
    is_admin: bool
