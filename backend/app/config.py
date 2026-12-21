import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError, field_validator

MAX_CONTENT_LENGTH = 16 * 1024
API_HOST = "localhost"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

ENV_KEYS = {
    "APP_ENV": "APP_ENV",
    "APP_SECRET_KEY": "SECRET_KEY",
    "APP_FRONTEND_ORIGIN": "FRONTEND_ORIGIN",
    "APP_API_ORIGIN": "API_ORIGIN",
    "APP_CHAT_MODE": "CHAT_MODE",
    "APP_LLM_MODE": "LLM_MODE",
    "APP_DATABASE_URL": "DATABASE_URL",
}


class ConfigurationError(RuntimeError):
    pass


class AppSettings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    APP_ENV: Literal["development", "testing"]
    SECRET_KEY: SecretStr
    FRONTEND_ORIGIN: Literal["https://localhost:8443"]
    API_ORIGIN: Literal["https://localhost:9443"]
    CHAT_MODE: Literal["classic", "conversation"] = "classic"
    LLM_MODE: Literal["simulated", "lmstudio"]
    TESTING: bool | None = None
    DATABASE_URL: SecretStr | None = None

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", secret) or re.fullmatch(r"(.+?)\1+", secret):
            raise ValueError("Invalid secret key")
        return value


def load_config(test_config: Mapping[str, object] | None = None) -> dict:
    try:
        environment = dotenv_values(ENV_FILE, interpolate=False)
    except (OSError, UnicodeError):
        raise ConfigurationError("Kunne ikke læse den lokale miljøfil.") from None

    environment.update(os.environ)
    if any(key.startswith("APP_") and key not in ENV_KEYS for key in environment):
        raise ConfigurationError("Der er angivet en ukendt APP_-indstilling.")
    if (environment.get("FLASK_DEBUG") or "").lower() not in ("", "0", "false", "no"):
        raise ConfigurationError("Debug må ikke aktiveres.")

    fixed_settings = {
        "DEBUG": False,
        "MAX_CONTENT_LENGTH": MAX_CONTENT_LENGTH,
        "TRUSTED_HOSTS": [API_HOST],
        "SESSION_COOKIE_SECURE": True,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Strict",
        "SESSION_COOKIE_DOMAIN": None,
    }
    settings = {
        key: environment[env_key]
        for env_key, key in ENV_KEYS.items()
        if env_key in environment
    }
    for key, value in (test_config or {}).items():
        if key in fixed_settings:
            expected = fixed_settings[key]
            if type(value) is not type(expected) or value != expected:
                raise ConfigurationError("En fast sikkerhedsindstilling må ikke ændres.")
        elif key in AppSettings.model_fields:
            settings[key] = value
        else:
            raise ConfigurationError("Der er angivet en ukendt testindstilling.")

    try:
        validated = AppSettings.model_validate(settings)
    except ValidationError:
        raise ConfigurationError("En obligatorisk APP_-indstilling mangler eller er ugyldig.") from None

    config = validated.model_dump()
    config["SECRET_KEY"] = validated.SECRET_KEY.get_secret_value()
    if validated.DATABASE_URL is not None:
        from .workshop.database import local_url

        try:
            config["DATABASE_URL"] = local_url(validated.DATABASE_URL.get_secret_value(), "llmp3_app")
        except ValueError:
            raise ConfigurationError("Ugyldig lokal databasekonfiguration.") from None
        expected_database = "llmp3_test" if validated.APP_ENV == "testing" else "llmp3_demo"
        if config["DATABASE_URL"].database != expected_database:
            raise ConfigurationError("Databasen passer ikke til det valgte miljø.")
    if validated.TESTING is None:
        config["TESTING"] = validated.APP_ENV == "testing"
    return config | fixed_settings
