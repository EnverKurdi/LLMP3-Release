import json
import os
import secrets

import pytest

from backend.app import config, create_app


@pytest.fixture(scope="session")
def api_environment():
    return {
        "APP_ENV": "testing",
        "APP_SECRET_KEY": secrets.token_hex(32),
        "APP_FRONTEND_ORIGIN": "https://localhost:8443",
        "APP_API_ORIGIN": "https://localhost:9443",
        "APP_LLM_MODE": "simulated",
    }


@pytest.fixture
def isolated_environment(monkeypatch, tmp_path, api_environment):
    for key in list(os.environ):
        if key.startswith("APP_") or key == "FLASK_DEBUG":
            monkeypatch.delenv(key)
    path = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", path)
    for key, value in api_environment.items():
        monkeypatch.setenv(key, value)
    return path


@pytest.fixture
def app(isolated_environment):
    return create_app()


@pytest.fixture
def base_url(api_environment):
    return api_environment["APP_API_ORIGIN"]


@pytest.fixture
def origin_headers(api_environment):
    return {"Origin": api_environment["APP_FRONTEND_ORIGIN"]}


@pytest.fixture
def sized_json():
    def make_payload(size):
        payload = json.dumps({"quantity": 3, "label": "æøå🙂"}, ensure_ascii=False).encode("utf-8")
        payload = payload.ljust(size, b" ")
        assert len(payload) == size
        return payload

    return make_payload
