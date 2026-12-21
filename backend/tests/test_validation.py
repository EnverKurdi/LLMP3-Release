import json

import pytest

from backend.app.security.access import public_endpoint
from backend.app.security.validation import StrictModel, validate_json

PATH = "/api/v1/test-json"


class Payload(StrictModel):
    quantity: int


@pytest.fixture
def client(app):
    @app.route(PATH, methods=["GET", "POST", "OPTIONS"])
    @public_endpoint
    def validate_request():
        payload = validate_json(Payload)
        if payload is None:
            return "", 204
        return payload.model_dump()

    return app.test_client()


@pytest.mark.parametrize("method", ["GET", "OPTIONS"])
def test_bodyless_methods_do_not_require_json(client, base_url, method):
    assert client.open(PATH, method=method, base_url=base_url).status_code == 204


def test_validation_returns_model_with_exact_body_limit(client, base_url):
    payload = json.dumps({"quantity": 3}).encode()
    response = client.post(PATH, base_url=base_url, data=payload.ljust(16384),
                           content_type="application/json; charset=utf-8")
    assert response.status_code == 200 and response.json == {"quantity": 3}


@pytest.mark.parametrize(("data", "content_type", "status", "code"), [
    (b"", "application/json", 400, "INVALID_INPUT"),
    (b"{", "application/json", 400, "INVALID_INPUT"),
    (b"\xff", "application/json", 400, "INVALID_INPUT"),
    (b'{"quantity": NaN}', "application/json", 400, "INVALID_INPUT"),
    (b"{}", "application/json", 422, "VALIDATION_ERROR"),
    (b"[]", "application/json", 422, "VALIDATION_ERROR"),
    (b"null", "application/json", 422, "VALIDATION_ERROR"),
    (b'{"quantity":"3"}', "application/json", 422, "VALIDATION_ERROR"),
    (b'{"quantity":true}', "application/json", 422, "VALIDATION_ERROR"),
    (b'{"quantity":3,"private-test-marker":1}', "application/json", 422, "VALIDATION_ERROR"),
    (b"{}", "text/plain", 415, "UNSUPPORTED_MEDIA_TYPE"),
    (b"{}", "application/problem+json", 415, "UNSUPPORTED_MEDIA_TYPE"),
    (b"{}", None, 415, "UNSUPPORTED_MEDIA_TYPE"),
    (b" " * 16385, "application/json", 413, "REQUEST_TOO_LARGE"),
], ids=["empty", "malformed", "encoding", "non-finite", "missing-field", "array", "null", "string",
        "boolean", "extra-field", "text", "problem-json", "missing-content-type", "oversized"])
def test_invalid_json_requests_return_safe_problems(client, base_url, origin_headers, data, content_type, status, code):
    response = client.post(PATH, base_url=base_url, headers=origin_headers, data=data, content_type=content_type)
    assert response.status_code == status and response.mimetype == "application/problem+json"
    assert response.json["code"] == code and response.json["status"] == status
    assert response.headers["Access-Control-Allow-Origin"] == origin_headers["Origin"]
    assert b"private-test-marker" not in response.data


@pytest.mark.parametrize("method", ["GET", "OPTIONS"])
def test_body_limit_applies_to_health_without_reading_body(app, base_url, method):
    response = app.test_client().open("/api/v1/health", method=method, base_url=base_url, data=b" " * 16385)
    assert response.status_code == 413
    assert response.json["code"] == "REQUEST_TOO_LARGE"
