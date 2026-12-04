"""Candidate HTTP policy. No database URL is loaded in the A1 bootstrap."""
import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


class ResponseCodes(BaseModel):
    model_config = ConfigDict(frozen=True)
    success: str = "SUCCESS"
    authentication: str = "AUTHENTICATION_REQUIRED"
    access_denied: str = "ACCESS_DENIED"
    validation: str = "VALIDATION_ERROR"
    unavailable: str = "RESOURCE_UNAVAILABLE"
    internal: str = "INTERNAL_ERROR"
    http_error: str = "HTTP_ERROR"


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    profile: Literal["bootstrap", "test"] = "bootstrap"
    api_prefix: str = "/api"
    enabled_modules: tuple[str, ...] = ()
    codes: ResponseCodes = ResponseCodes()

    @field_validator("api_prefix")
    @classmethod
    def valid_prefix(cls, value):
        if not value.startswith("/") or value.endswith("/") or any(c in value for c in "?# "):
            raise ValueError("API prefix must be an absolute path without trailing slash")
        return value

    @field_validator("enabled_modules")
    @classmethod
    def unique_modules(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Duplicate module registration")
        return value

    @classmethod
    def from_env(cls):
        # Intentionally do not read ELDERCARE_DATABASE_URL or initialize persistence.
        return cls(profile=os.environ.get("ELDERCARE_API_PROFILE", "bootstrap"),
                   api_prefix=os.environ.get("ELDERCARE_API_PREFIX", "/api"))
