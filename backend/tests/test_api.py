from http import HTTPStatus

import pytest
from werkzeug.datastructures import WWWAuthenticate
from werkzeug.exceptions import TooManyRequests, Unauthorized

from backend.app.errors import APIError
from backend.app.security.access import public_endpoint

HEALTH = "/api/v1/health"
PROBLEM_CODES = [
    (400, "INVALID_INPUT"), (401, "AUTHENTICATION_REQUIRED"), (403, "ACCESS_DENIED"),
    (404, "NOT_FOUND"), (405, "METHOD_NOT_ALLOWED"), (409, "CONFLICT"),
    (413, "REQUEST_TOO_LARGE"), (415, "UNSUPPORTED_MEDIA_TYPE"), (422, "VALIDATION_ERROR"),
    (429, "RATE_LIMIT_EXCEEDED"), (500, "INTERNAL_ERROR"), (503, "SERVICE_UNAVAILABLE"),
]


def assert_security_headers(response):
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_health_returns_only_status(app, base_url, origin_headers):
    response = app.test_client().get(HEALTH, base_url=base_url, headers=origin_headers)
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.json == {"status": "ok"}
    assert response.headers["Access-Control-Allow-Origin"] == origin_headers["Origin"]
    assert "Access-Control-Allow-Credentials" not in response.headers
    assert "Origin" in response.vary
    assert "Set-Cookie" not in response.headers
    assert_security_headers(response)


@pytest.mark.parametrize("origin", [
    None, "null", "http://localhost:8443", "https://localhost:9443",
    "https://localhost:8443/", "https://LOCALHOST:8443", "https://localhost.invalid:8443",
])
def test_only_exact_origin_gets_cors(app, base_url, origin):
    headers = {} if origin is None else {"Origin": origin}
    response = app.test_client().get(HEALTH, base_url=base_url, headers=headers)
    assert response.status_code == (200 if origin is None else 403)
    assert not any(name.lower().startswith("access-control-") for name, _ in response.headers)


@pytest.mark.parametrize("path", ["/", "/static/logo.png", "/api/v10/health", "/api/v1%252fhealth"])
def test_cors_is_confined_to_api(app, base_url, origin_headers, path):
    response = app.test_client().get(path, base_url=base_url, headers=origin_headers)
    assert response.status_code == 404
    assert "Access-Control-Allow-Origin" not in response.headers


def test_valid_preflight_and_allowed_request_headers(app, base_url, origin_headers):
    response = app.test_client().options(HEALTH, base_url=base_url, headers=origin_headers | {
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "content-type, X-Test-Header",
        "Access-Control-Request-Private-Network": "true",
    })
    assert response.status_code == 200 and response.data == b""
    assert response.mimetype != "text/html"
    assert response.headers["Access-Control-Allow-Origin"] == origin_headers["Origin"]
    assert response.headers["Access-Control-Allow-Headers"] == "content-type"
    assert set(response.headers["Access-Control-Allow-Methods"].split(", ")) == {"GET", "OPTIONS"}
    assert response.headers.get("Access-Control-Allow-Private-Network") != "true"
    assert_security_headers(response)


def test_post_preflight_does_not_authorize_method(app, base_url, origin_headers):
    response = app.test_client().options(HEALTH, base_url=base_url, headers=origin_headers | {
        "Access-Control-Request-Method": "POST",
    })
    assert "POST" not in response.headers.get("Access-Control-Allow-Methods", "")


@pytest.mark.parametrize(("method", "path", "status", "code"), [
    ("GET", "/api/v1/missing", 404, "NOT_FOUND"),
    ("POST", HEALTH, 405, "METHOD_NOT_ALLOWED"),
])
def test_routing_errors_keep_status_headers_and_cors(app, base_url, origin_headers, method, path, status, code):
    response = app.test_client().open(path, method=method, base_url=base_url, headers=origin_headers)
    assert response.status_code == status and response.mimetype == "application/problem+json"
    assert response.json["code"] == code
    assert response.headers["Access-Control-Allow-Origin"] == origin_headers["Origin"]
    if status == 405:
        assert {"GET", "HEAD", "OPTIONS"} == set(response.headers["Allow"].split(", "))
    assert_security_headers(response)


@pytest.mark.parametrize("host", ["127.0.0.1", "www.vaerksted.test", "localhost.invalid"])
def test_untrusted_host_is_rejected(app, origin_headers, host):
    response = app.test_client().get(HEALTH, base_url=f"https://{host}", headers=origin_headers)
    assert response.status_code == 400
    assert response.mimetype == "application/problem+json"
    assert response.json["code"] == "INVALID_INPUT"
    assert host not in response.get_data(as_text=True)


@pytest.mark.parametrize("method", ["GET", "HEAD", "OPTIONS", "POST"])
def test_unmarked_route_fails_closed(app, base_url, origin_headers, method):
    path = "/api/v1/test-private"

    @app.get(path)
    def private():
        pytest.fail("The private view was called")

    response = app.test_client().open(path, method=method, base_url=base_url, headers=origin_headers | {
        "Access-Control-Request-Method": "GET",
    })
    assert response.status_code == (405 if method == "POST" else 403)
    assert response.mimetype == "application/problem+json"
    if method != "HEAD":
        assert response.json["code"] == ("METHOD_NOT_ALLOWED" if method == "POST" else "ACCESS_DENIED")


@pytest.mark.parametrize(("status", "code"), PROBLEM_CODES)
def test_api_error_contract(app, base_url, origin_headers, status, code):
    path = "/api/v1/test-problem"

    @app.get(path)
    @public_endpoint
    def problem():
        raise APIError(status)

    response = app.test_client().get(path, base_url=base_url, headers=origin_headers)
    assert response.status_code == status
    assert response.mimetype == "application/problem+json"
    assert response.json == {
        "type": "about:blank", "title": HTTPStatus(status).phrase,
        "status": status, "detail": response.json["detail"], "code": code,
    }
    assert isinstance(response.json["detail"], str) and response.json["detail"].endswith(".")
    assert response.headers["Access-Control-Allow-Origin"] == origin_headers["Origin"]
    assert_security_headers(response)


@pytest.mark.parametrize(("error", "status", "header", "value"), [
    (Unauthorized("private-test-marker", www_authenticate=WWWAuthenticate("Basic", {"realm": "test"})),
     401, "WWW-Authenticate", "Basic realm=test"),
    (TooManyRequests("private-test-marker", retry_after=12), 429, "Retry-After", "12"),
])
def test_http_exception_preserves_protocol_headers(app, base_url, error, status, header, value):
    @app.get("/api/v1/test-http-error")
    @public_endpoint
    def http_error():
        raise error

    response = app.test_client().get("/api/v1/test-http-error", base_url=base_url)
    assert response.status_code == status and response.mimetype == "application/problem+json"
    assert response.headers[header] == value
    assert b"private-test-marker" not in response.data
    assert_security_headers(response)


def test_unexpected_error_is_safe_in_response_and_logs(app, base_url, caplog):
    @app.get("/api/v1/test-crash")
    @public_endpoint
    def crash():
        raise RuntimeError("private-test-marker")

    response = app.test_client().get("/api/v1/test-crash", base_url=base_url)
    assert response.status_code == 500 and response.json["code"] == "INTERNAL_ERROR"
    assert b"private-test-marker" not in response.data
    assert "INTERNAL_ERROR" in caplog.text and "private-test-marker" not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)
    assert_security_headers(response)
