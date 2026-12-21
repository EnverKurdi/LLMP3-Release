import secrets
import socket
import sqlite3

import pytest

from backend.app import create_app
from backend.app.config import ConfigurationError
from backend.app.security.access import public_endpoint
from backend.app.security.validation import StrictModel, validate_json

pytestmark = pytest.mark.i01_delta

HEALTH = "/api/v1/health"


@pytest.mark.parametrize("length", [63, 64, 65])
def test_secret_hex_length_I01_T06(isolated_environment, monkeypatch, length):
    monkeypatch.setenv("APP_SECRET_KEY", secrets.token_hex(33)[:length])
    if length == 64:
        assert len(create_app().secret_key) == length
    else:
        with pytest.raises(ConfigurationError):
            create_app()


@pytest.mark.parametrize("origin", ["*", "http://localhost:8443"])
def test_insecure_origin_configuration_I01_T23_T24(isolated_environment, monkeypatch, origin):
    monkeypatch.setenv("APP_FRONTEND_ORIGIN", origin)
    with pytest.raises(ConfigurationError):
        create_app()


@pytest.mark.parametrize("origin", [
    "https://elsewhere.invalid", "https://sub.localhost:8443", "https://localhost:8443/path",
    "https://localhost:8443?example=1", "https://localhost:8443#example",
    "https://example:synthetic@localhost:8443",
])
def test_additional_origin_variants_I01_T25(app, base_url, origin):
    response = app.test_client().get(HEALTH, base_url=base_url, headers={"Origin": origin})
    assert response.status_code == 403
    assert "Access-Control-Allow-Origin" not in response.headers


@pytest.mark.parametrize("path", ["/index.html", "/static/site.css", "/static/site.js"])
def test_web_files_are_unavailable_I01_T19(app, base_url, path):
    response = app.test_client().get(path, base_url=base_url)
    assert response.status_code == 404
    assert response.mimetype == "application/problem+json"


def test_direct_request_cannot_execute_private_view_I01_T31_T33(app, base_url):
    calls = []

    @app.post("/api/v1/test-private")
    def private():
        calls.append("executed")
        return ""

    response = app.test_client().post("/api/v1/test-private", base_url=base_url, json={"value": 1})
    assert response.status_code == 403
    assert calls == []


class Payload(StrictModel):
    quantity: int
    label: str


@pytest.fixture
def validation_client(app):
    @app.post("/api/v1/test-json")
    @public_endpoint
    def validate_request():
        return validate_json(Payload).model_dump()

    return app.test_client()


@pytest.mark.parametrize("payload", [True, 3, "example"])
def test_primitive_json_I01_T42(validation_client, base_url, payload):
    response = validation_client.post("/api/v1/test-json", base_url=base_url, json=payload)
    assert response.status_code == 422


@pytest.mark.parametrize(("size", "expected"), [(16383, 200), (16384, 200), (16385, 413), (65536, 413)])
def test_utf8_json_size_I01_T46_T50(validation_client, base_url, sized_json, size, expected):
    response = validation_client.post("/api/v1/test-json", base_url=base_url,
                                      data=sized_json(size), content_type="application/json")
    assert response.status_code == expected
    if expected == 200:
        assert response.json == {"quantity": 3, "label": "æøå🙂"}
    else:
        assert response.json["code"] == "REQUEST_TOO_LARGE"


def test_technical_error_omits_request_data_I01_T58_T65_T67(app, base_url, caplog):
    markers = {key: secrets.token_hex(8) for key in ("body", "cookie", "token", "password", "exception")}
    app.config["SECRET_KEY"] = secrets.token_hex(32)

    @app.post("/api/v1/test-crash")
    @public_endpoint
    def crash():
        raise RuntimeError(f"private exception {markers['exception']} /private/example/server.py")

    client = app.test_client()
    client.set_cookie("session", markers["cookie"], domain="localhost")
    response = client.post("/api/v1/test-crash", base_url=base_url,
                           headers={"Authorization": f"Bearer {markers['token']}"},
                           json={"message": markers["body"], "password": markers["password"]})
    assert response.status_code == 500
    observed = response.get_data(as_text=True) + caplog.text
    assert "INTERNAL_ERROR" in caplog.text
    for private_value in (*markers.values(), app.secret_key, "Traceback", "/private/example/server.py"):
        assert private_value not in observed


def test_startup_and_health_do_not_connect_I01_T03_T68(isolated_environment, base_url, monkeypatch):
    def unexpected_connection(*args, **kwargs):
        pytest.fail("Unexpected database or network connection")

    monkeypatch.setattr(sqlite3, "connect", unexpected_connection)
    monkeypatch.setattr(socket.socket, "connect", unexpected_connection)
    monkeypatch.setattr(socket.socket, "connect_ex", unexpected_connection)
    monkeypatch.setattr(socket, "getaddrinfo", unexpected_connection)
    app = create_app()
    response = app.test_client().get(HEALTH, base_url=base_url)
    assert response.status_code == 200 and response.json == {"status": "ok"}
