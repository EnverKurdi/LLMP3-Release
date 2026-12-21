from flask import request


def register_security_headers(app):
    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.method == "OPTIONS" and response.is_sequence and not response.get_data():
            response.headers.pop("Content-Type", None)
        return response
