import os
import secrets

import pytest

from backend.app import create_app
from backend.app.config import ConfigurationError


def test_factory_creates_independent_apps(app):
    other = create_app({"APP_ENV": "development", "SECRET_KEY": secrets.token_hex(32)})
    assert app is not other
    assert app.testing is True and other.testing is False
    assert app.secret_key != other.secret_key
    assert app.config["TRUSTED_HOSTS"] is not other.config["TRUSTED_HOSTS"]
    assert app.static_folder is None
    assert {rule.rule for rule in app.url_map.iter_rules()} == {"/api/v1/health"}
    assert app.config["DEBUG"] is False
    assert app.config["MAX_CONTENT_LENGTH"] == 16384
    assert app.config["TRUSTED_HOSTS"] == ["localhost"]
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Strict"
    assert app.config["SESSION_COOKIE_DOMAIN"] is None


def test_dotenv_fallback_and_process_environment_precedence(
    isolated_environment, api_environment, monkeypatch
):
    file_secret = secrets.token_hex(32)
    file_values = api_environment | {"APP_SECRET_KEY": file_secret, "APP_ENV": "development"}
    isolated_environment.write_text(
        "".join(f"{key}={value}\n" for key, value in file_values.items()), encoding="utf-8"
    )
    for key in file_values.keys() - {"APP_ENV"}:
        monkeypatch.delenv(key)

    app = create_app()
    assert app.secret_key == file_secret
    assert app.testing is True
    assert "APP_SECRET_KEY" not in os.environ

    monkeypatch.setenv("APP_SECRET_KEY", "")
    with pytest.raises(ConfigurationError):
        create_app()


@pytest.mark.parametrize("key", [
    "APP_ENV", "APP_SECRET_KEY", "APP_FRONTEND_ORIGIN", "APP_API_ORIGIN", "APP_LLM_MODE",
])
def test_missing_environment_setting_aborts_startup(key, isolated_environment, monkeypatch):
    monkeypatch.delenv(key)
    with pytest.raises(ConfigurationError):
        create_app()


@pytest.mark.parametrize(("key", "value"), [
    ("APP_SECRET_KEY", "private-config-marker"),
    ("APP_SECRET_KEY", "0" * 64),
    ("APP_SECRET_KEY", "0123456789abcdef" * 4),
    ("APP_ENV", "production"),
    ("APP_FRONTEND_ORIGIN", "https://localhost:8443/"),
    ("APP_API_ORIGIN", "http://localhost:9443"),
    ("APP_LLM_MODE", "live"),
    ("APP_UNRECOGNIZED", "private-config-marker"),
    ("FLASK_DEBUG", "yes"),
])
def test_invalid_environment_aborts_safely(key, value, isolated_environment, monkeypatch):
    monkeypatch.setenv(key, value)
    with pytest.raises(ConfigurationError) as error:
        create_app()
    assert value not in str(error.value)


@pytest.mark.parametrize("overrides", [
    {"DEBUG": True},
    {"MAX_CONTENT_LENGTH": 16385},
    {"MAX_CONTENT_LENGTH": 16384.0},
    {"TRUSTED_HOSTS": [".localhost"]},
    {"SESSION_COOKIE_SECURE": False},
    {"SESSION_COOKIE_HTTPONLY": False},
    {"SESSION_COOKIE_SAMESITE": "Lax"},
    {"SESSION_COOKIE_DOMAIN": ".vaerksted.test"},
    {"FRONTEND_ORIGIN": "https://other.invalid"},
    {"API_ORIGIN": "https://other.invalid"},
    {"LLM_MODE": "live"},
    {"SECRET_KEY": ""},
    {"APP_ENV": "production"},
    {"TESTING": "true"},
    {"PROPAGATE_EXCEPTIONS": True},
])
def test_overrides_cannot_weaken_validation(overrides, isolated_environment):
    with pytest.raises(ConfigurationError):
        create_app(overrides)
