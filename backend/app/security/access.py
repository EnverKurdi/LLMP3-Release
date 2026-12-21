from flask import request

from ..errors import APIError


def public_endpoint(view):
    view.is_public = True
    return view


def authenticated_endpoint(role):
    def mark(view):
        view.required_role = role
        return view
    return mark


def register_access_control(app):
    @app.before_request
    def require_public_endpoint():
        if request.endpoint is None:
            return  # Let Flask handle host and routing errors.

        # Flask's automatic OPTIONS follows the same access rule as its view.
        view = app.view_functions[request.endpoint]
        if getattr(view, "is_public", False) is True:
            return
        role = getattr(view, "required_role", None)
        if role and app.config.get("DATABASE_URL"):
            if request.method == "OPTIONS":
                return
            from flask_login import current_user

            if request.environ.get("llmp3.session_unavailable"):
                raise APIError(503)
            if not current_user.is_authenticated:
                raise APIError(401)
            if role == "authenticated" or current_user.role == role:
                return
        raise APIError(403)
