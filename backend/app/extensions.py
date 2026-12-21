import re

from flask import request
from flask_cors import CORS

from .errors import APIError

API_PREFIX = "/api/v1/"
cors = CORS()


def init_extensions(app):
    frontend_origin = app.config["FRONTEND_ORIGIN"]

    @app.before_request
    def validate_browser_origin():
        if request.routing_exception is None and request.path.startswith(API_PREFIX):
            origin = request.headers.get("Origin")
            if origin is not None and origin != frontend_origin:
                raise APIError(403)

    @app.after_request
    def limit_cors_to_api(response):
        # Flask-CORS unquotes the path again when choosing its resources.
        if not request.path.startswith(API_PREFIX):
            for name in set(response.headers.keys()):
                if name.lower().startswith("access-control-"):
                    response.headers.remove(name)
        return response

    sessions_enabled = bool(app.config.get("DATABASE_URL"))
    credential_paths = r"\A/api/v1/(?:auth|customer|foreman)/.*\Z"
    exact_origin = re.compile(r"\A" + re.escape(frontend_origin) + r"\Z")
    public_options = {
        "origins": [exact_origin], "always_send": False, "allow_private_network": False,
        "methods": ["GET", "OPTIONS"], "allow_headers": [re.compile(r"\AContent-Type\Z", re.I | re.ASCII)],
        "supports_credentials": False,
    }
    resources = {r"\A/api/v1/.*\Z": public_options}
    if sessions_enabled:
        resources[credential_paths] = public_options | {
            "methods": ["GET", "POST", "OPTIONS"], "supports_credentials": True,
            "allow_headers": [re.compile(r"\A(?:Content-Type|X-CSRF-Token)\Z", re.I | re.ASCII)],
        }
        resources[r"\A/api/v1/chat\Z"] = public_options | {"methods": ["POST", "OPTIONS"]}
    cors.init_app(app, resources=resources, intercept_exceptions=False)
