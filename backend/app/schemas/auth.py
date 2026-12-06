from datetime import date
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.enums import Language
from app.schemas.common import UserOut, normalise_phone

SelfRegisterRole = Literal["client", "therapist", "clinic_admin", "guardian"]


class RegisterRequest(BaseModel):
    role: SelfRegisterRole
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    password: str | None = Field(default=None, max_length=256)
    phone: str | None = None
    otp_code: str | None = Field(default=None, max_length=10)
    language: Language = Language.EN
    date_of_birth: date | None = None
    guardian_invite_token: str | None = Field(default=None, max_length=200)
    accept_terms: bool

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Name is required")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return normalise_phone(v) if v else None

    @field_validator("email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        return v.lower() if v else None

    @model_validator(mode="after")
    def _check(self) -> "RegisterRequest":
        if not self.accept_terms:
            raise ValueError("Please accept the terms and privacy policy to continue")
        if self.role in ("therapist", "clinic_admin", "guardian"):
            if not (self.email and self.password):
                raise ValueError("This account type requires an email address and password")
        if self.email and not self.password:
            raise ValueError("A password is required when registering with email")
        if not self.email and not self.phone:
            raise ValueError("Register with an email address or a mobile number")
        if self.phone and not self.email and not self.otp_code:
            raise ValueError("Enter the code sent to your mobile number")
        if self.role == "client" and self.date_of_birth is None:
            raise ValueError("Date of birth is required")
        if self.role == "guardian" and not self.guardian_invite_token:
            raise ValueError("Guardian accounts can only be created from an invitation")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)
    totp_code: str | None = Field(default=None, max_length=10)


class OTPRequest(BaseModel):
    phone: str
    purpose: Literal["register", "login", "reauth"]

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalise_phone(v)


class OTPLoginRequest(BaseModel):
    phone: str
    code: str = Field(max_length=10)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalise_phone(v)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class TokenOnly(BaseModel):
    token: str = Field(max_length=300)


class EmailOnly(BaseModel):
    email: EmailStr


class PasswordReset(BaseModel):
    token: str = Field(max_length=300)
    new_password: str = Field(max_length=256)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class ReauthRequest(BaseModel):
    password: str | None = Field(default=None, max_length=256)
    otp_code: str | None = Field(default=None, max_length=10)
    totp_code: str | None = Field(default=None, max_length=10)


class MFASetupOut(BaseModel):
    secret: str
    provisioning_uri: str


class CodeIn(BaseModel):
    code: str = Field(max_length=10)
