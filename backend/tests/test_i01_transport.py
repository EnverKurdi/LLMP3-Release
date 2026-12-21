import http.client
import json
import shutil
import socket
import ssl
import subprocess
import sys

import pytest

from backend.tests.test_server import (
    API_PORT, FRONTEND_PORT, HOST, LOOPBACK, ROOT, LoopbackHTTPSConnection, caddy, exchange, loopback_port,
    run_caddy, run_server, server_environment,
)

pytestmark = pytest.mark.i01_delta


@pytest.fixture(scope="module")
def post_backend(server_environment, tmp_path_factory):
    port = loopback_port(8000)
    directory = tmp_path_factory.mktemp("post-backend")
    shutil.copytree(ROOT / "backend/app", directory / "app", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "backend/wsgi.py", directory)
    runner = directory / "run_test_server.py"
    runner.write_text('''
import runpy

from flask import request

import app
from app.security.access import public_endpoint
from app.security.validation import StrictModel, validate_json


class Payload(StrictModel):
    quantity: int
    label: str


create_app = app.create_app


def create_test_app():
    instance = create_app()

    @instance.post("/api/v1/test-json")
    @public_endpoint
    def echo():
        return validate_json(Payload).model_dump()

    @instance.get("/api/v1/test-transport")
    @public_endpoint
    def transport():
        return {"client": request.remote_addr, "scheme": request.scheme, "host": request.host}

    return instance


app.create_app = create_test_app
runpy.run_path(__file__.replace("run_test_server.py", "wsgi.py"), run_name="__main__")
''', encoding="utf-8")
    log_path = directory / "waitress.log"
    with run_server([sys.executable, runner], server_environment, port, log_path) as process:
        yield process, port, log_path


@pytest.fixture(scope="module")
def post_tls(post_backend, caddy, tmp_path_factory):
    port = loopback_port(API_PORT)
    with run_caddy(caddy, port, tmp_path_factory.mktemp("post-caddy")) as (context, process):
        yield port, context, process


@pytest.fixture(scope="module")
def post_proxy(post_tls):
    return post_tls[:2]


@pytest.mark.parametrize("via_proxy", [False, True], ids=["waitress", "https"])
@pytest.mark.parametrize(("checks", "chunked"), [
    pytest.param(((16383, 200),), False, id="16383-False-200"),
    pytest.param(((16384, 200),), False, id="16384-False-200"),
    pytest.param(((16385, 413),), False, id="16385-False-413"),
    pytest.param(((65536, 413),), False, id="65536-False-413"),
    pytest.param(((16000, 200),), True, id="16000-True-200"),
    pytest.param(((16383, 200), (16384, 200), (16385, 413)), True, id="16383-True-200"),
    pytest.param(((16385, 413),), True, id="16385-True-413"),
])
def test_post_size_and_transfer_I01_T46_T51(post_backend, request, sized_json, via_proxy, checks, chunked):
    for size, expected in checks:
        if via_proxy:
            connection = LoopbackHTTPSConnection(*request.getfixturevalue("post_proxy"))
        else:
            connection = http.client.HTTPConnection(LOOPBACK, post_backend[1], timeout=3)
        payload = sized_json(size)
        body = [payload[:8192], payload[8192:]] if chunked else payload
        status, headers, response = exchange(connection, method="POST", path="/api/v1/test-json",
                                             headers={"Content-Type": "application/json"}, body=body, chunked=chunked)
        assert status == expected, f"Expected {expected} for {size} bytes, chunked={chunked}, got {status}"
        if expected == 200:
            assert json.loads(response) == {"quantity": 3, "label": "æøå🙂"}
        elif via_proxy:
            assert headers.get_content_type() == "application/problem+json"
            assert json.loads(response)["code"] == "REQUEST_TOO_LARGE"
        else:
            assert headers.get_content_type() == "text/plain"
            assert b"Traceback" not in response


def test_isolated_startup_log_I01_T02_T63(post_backend, server_environment):
    process, _, log = post_backend
    assert process.poll() is None
    assert server_environment["APP_SECRET_KEY"] not in log.read_text()


@pytest.mark.parametrize("trust_local_ca", [False, True], ids=["untrusted-ca", "wrong-hostname"])
def test_tls_rejects_bad_trust_or_hostname_I01_T81(post_proxy, trust_local_ca):
    port, trusted_context = post_proxy
    context = trusted_context if trust_local_ca else ssl.create_default_context()
    hostname = "other.invalid" if trust_local_ca else HOST
    with socket.create_connection((LOOPBACK, port), timeout=3) as connection:
        expected_error = ssl.SSLError if trust_local_ca else ssl.SSLCertVerificationError
        with pytest.raises(expected_error):
            context.wrap_socket(connection, server_hostname=hostname)


def test_caddy_uses_transport_metadata_I01_T82(post_proxy):
    status, _, body = exchange(LoopbackHTTPSConnection(*post_proxy), path="/api/v1/test-transport", headers={
        "X-Forwarded-For": "192.0.2.1", "X-Forwarded-Host": "example.invalid",
        "X-Forwarded-Proto": "http", "Forwarded": "for=192.0.2.1;proto=http",
    })
    assert status == 200
    assert json.loads(body) == {"client": LOOPBACK, "scheme": "https", "host": HOST}


def test_local_listener_bindings_I01_T77_T83(post_backend, post_tls):
    lsof = shutil.which("lsof")
    if lsof is None:
        pytest.skip("lsof is unavailable")

    def addresses_for(process, protocol, listening=False):
        command = [lsof, "-nP", "-a", "-p", str(process.pid), f"-i{protocol}", "-Fn"]
        if listening:
            command.append("-sTCP:LISTEN")
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
        assert result.returncode in {0, 1}, result.stderr
        return {line[1:] for line in result.stdout.splitlines() if line.startswith("n")}

    process, waitress_port, _ = post_backend
    assert addresses_for(process, "TCP", listening=True) == {f"{LOOPBACK}:{waitress_port}"}
    port, _, proxy = post_tls
    addresses = {f"{host}:{listener}" for host in (LOOPBACK, "[::1]")
                 for listener in (FRONTEND_PORT, port)}
    assert addresses_for(proxy, "TCP", listening=True) == addresses
    assert addresses_for(proxy, "UDP") <= addresses
