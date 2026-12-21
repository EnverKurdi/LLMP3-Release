import errno
import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CADDYFILE = ROOT / "infrastructure" / "Caddyfile"
HOST = "localhost"
LOOPBACK = "127.0.0.1"
FRONTEND_PORT = 8443
API_PORT = 9443
HEALTH = "/api/v1/health"


@pytest.fixture(scope="module")
def server_environment(api_environment):
    environment = {
        key: value for key, value in os.environ.items()
        if not key.startswith("APP_") and key != "FLASK_DEBUG"
    }
    return environment | api_environment


def loopback_port(port):
    with socket.socket() as listener:
        try:
            listener.bind((LOOPBACK, port))
        except OSError as error:
            if error.errno in {errno.EACCES, errno.EPERM, errno.EADDRINUSE}:
                pytest.skip(f"Loopback port {port or '(ephemeral)'} unavailable: {error.strerror}")
            raise
        return listener.getsockname()[1]


@contextmanager
def run_server(command, environment, port, log_path):
    with log_path.open("wb") as log:
        process = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=log, stderr=log)
        try:
            for _ in range(100):
                if process.poll() is not None:
                    pytest.fail(f"{command[0]} exited during startup. {log_path.read_text()}")
                try:
                    with socket.create_connection((LOOPBACK, port), timeout=0.1):
                        break
                except ConnectionRefusedError:
                    time.sleep(0.05)
            else:
                pytest.fail(f"Server did not listen on {LOOPBACK}:{port}. {log_path.read_text()}")
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


@pytest.fixture(scope="module")
def waitress_port(server_environment, tmp_path_factory):
    port = loopback_port(8000)
    log_path = tmp_path_factory.mktemp("waitress") / "server.log"
    with run_server([sys.executable, "backend/wsgi.py"], server_environment, port, log_path):
        yield port


@pytest.fixture(scope="module")
def caddy():
    binary = shutil.which("caddy")
    if binary is None:
        pytest.skip("Caddy is not installed")
    return binary


def private_caddy_environment(directory):
    return os.environ | {
        "XDG_CONFIG_HOME": str(directory / "config"),
        "XDG_DATA_HOME": str(directory / "data"),
    }


@contextmanager
def run_caddy(caddy, port, directory):
    config = CADDYFILE
    if port != API_PORT:
        frontend_port = loopback_port(0)
        config = directory / "Caddyfile"
        config.write_text(CADDYFILE.read_text()
                          .replace(f"https://{HOST}:{API_PORT} {{", f"https://{HOST}:{port} {{", 1)
                          .replace(f"https://{HOST}:{FRONTEND_PORT} {{", f"https://{HOST}:{frontend_port} {{", 1))
    command = [caddy, "run", "--config", config, "--adapter", "caddyfile"]
    root_certificate = directory / "data/caddy/pki/authorities/local/root.crt"
    with run_server(command, private_caddy_environment(directory), port, directory / "caddy.log") as process:
        context = ssl.create_default_context(cafile=str(root_certificate))
        # Caddy can have a listening socket before its leaf certificate is ready.
        for attempt in range(60):
            try:
                with socket.create_connection((LOOPBACK, port), timeout=1) as raw_socket:
                    with context.wrap_socket(raw_socket, server_hostname=HOST):
                        break
            except ssl.SSLError:
                if attempt == 59:
                    raise
                time.sleep(0.05)
        yield context, process


class LoopbackHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        raw_socket = socket.create_connection((LOOPBACK, self.port), self.timeout)
        try:
            self.sock = self.ssl_context.wrap_socket(raw_socket, server_hostname=self.host)
        except Exception:
            raw_socket.close()
            raise

    def __init__(self, port, ssl_context):
        super().__init__(HOST, port, timeout=3, context=ssl_context)
        self.ssl_context = ssl_context


@pytest.fixture(scope="module")
def https_listener(caddy, waitress_port, tmp_path_factory):
    port = loopback_port(0)
    with run_caddy(caddy, port, tmp_path_factory.mktemp("caddy")) as (context, _):
        yield port, context


def exchange(connection, *, method="GET", path=HEALTH, headers=None, body=None, chunked=False):
    try:
        connection.request(method, path, body=body, headers={"Host": HOST} | (headers or {}),
                           encode_chunked=chunked)
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


def test_invalid_configuration_stops_wsgi_entrypoint(server_environment):
    marker = "private-config-marker"
    result = subprocess.run(
        [sys.executable, "backend/wsgi.py"], cwd=ROOT,
        env=server_environment | {"APP_SECRET_KEY": marker},
        capture_output=True, text=True, timeout=5,
    )
    assert result.returncode == 1
    assert "APP_-indstilling" in result.stderr
    assert marker not in result.stderr + result.stdout
    assert "Traceback" not in result.stderr


def test_caddyfile_validates(caddy, tmp_path):
    result = subprocess.run(
        [caddy, "validate", "--config", CADDYFILE, "--adapter", "caddyfile"],
        cwd=ROOT, env=private_caddy_environment(tmp_path), capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(("size", "expected"), [(0, 200), (16384, 200), (16385, 413)])
def test_waitress_health_and_transport_limit(waitress_port, size, expected):
    status, headers, body = exchange(http.client.HTTPConnection(LOOPBACK, waitress_port, timeout=3),
                                     body=b" " * size)
    assert status == expected
    if status == 200:
        assert headers.get_content_type() == "application/json"
        assert json.loads(body) == {"status": "ok"}


def test_configured_https_port(caddy, waitress_port, tmp_path):
    port = loopback_port(API_PORT)
    with run_caddy(caddy, port, tmp_path) as (context, _):
        status, _, body = exchange(LoopbackHTTPSConnection(port, context))
    assert status == 200 and json.loads(body) == {"status": "ok"}


def test_https_health_and_preflight(https_listener, origin_headers):
    status, headers, body = exchange(LoopbackHTTPSConnection(*https_listener), headers=origin_headers)
    assert status == 200 and json.loads(body) == {"status": "ok"}
    assert headers["Access-Control-Allow-Origin"] == origin_headers["Origin"]
    status, headers, body = exchange(LoopbackHTTPSConnection(*https_listener), method="OPTIONS",
                                     headers=origin_headers | {"Access-Control-Request-Method": "GET"})
    assert status == 200 and body == b""
    assert "GET" in headers["Access-Control-Allow-Methods"]


@pytest.mark.parametrize(("path", "cors_expected"), [(HEALTH, True), ("/API/v1/health", False)])
def test_caddy_returns_safe_oversize_response(https_listener, origin_headers, path, cors_expected):
    status, headers, body = exchange(LoopbackHTTPSConnection(*https_listener), path=path,
                                     body=b" " * 16385, headers=origin_headers)
    assert status == 413 and headers.get_content_type() == "application/problem+json"
    assert json.loads(body)["code"] == "REQUEST_TOO_LARGE"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cache-Control"] == "no-store"
    assert headers["Referrer-Policy"] == "no-referrer"
    assert headers.get("Access-Control-Allow-Origin") == (origin_headers["Origin"] if cors_expected else None)


@pytest.mark.parametrize(("size", "expected"), [(16000, 200), (16384, 200), (16385, 413)])
def test_chunked_body_limit_through_https(https_listener, size, expected):
    status, headers, body = exchange(LoopbackHTTPSConnection(*https_listener),
                                     body=[b" " * 8192, b" " * (size - 8192)], chunked=True)
    assert status == expected
    assert headers.get_content_type() == ("application/problem+json" if status == 413 else "application/json")

