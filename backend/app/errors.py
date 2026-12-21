from http import HTTPStatus

from werkzeug.exceptions import HTTPException

PROBLEMS = {
    400: ("INVALID_INPUT", "Anmodningen indeholder ugyldige oplysninger."),
    401: ("AUTHENTICATION_REQUIRED", "Anmodningen kræver godkendelse."),
    403: ("ACCESS_DENIED", "Du har ikke adgang til denne ressource."),
    404: ("NOT_FOUND", "Ressourcen blev ikke fundet."),
    405: ("METHOD_NOT_ALLOWED", "HTTP-metoden er ikke tilladt for denne ressource."),
    409: ("CONFLICT", "Anmodningen er i konflikt med ressourcens aktuelle tilstand."),
    413: ("REQUEST_TOO_LARGE", "Anmodningen er for stor."),
    415: ("UNSUPPORTED_MEDIA_TYPE", "Anmodningen skal bruge medietypen application/json."),
    422: ("VALIDATION_ERROR", "Anmodningens felter eller datatyper er ugyldige."),
    429: ("RATE_LIMIT_EXCEEDED", "Der er sendt for mange anmodninger."),
    500: ("INTERNAL_ERROR", "Der opstod en intern fejl."),
    503: ("SERVICE_UNAVAILABLE", "Tjenesten er midlertidigt utilgængelig."),
}


class APIError(Exception):
    def __init__(self, status: int):
        super().__init__(status)
        self.status = status


def register_error_handlers(app):
    def problem_response(response):
        status = response.status_code
        code, detail = PROBLEMS.get(status, ("HTTP_ERROR", "Anmodningen kunne ikke behandles."))
        try:
            title = HTTPStatus(status).phrase
        except ValueError:
            title = "HTTP Error"
        response.set_data(app.json.dumps({
            "type": "about:blank",
            "title": title,
            "status": status,
            "detail": detail,
            "code": code,
        }))
        response.content_type = "application/problem+json"
        return response

    @app.errorhandler(APIError)
    def handle_api_error(error):
        return problem_response(app.response_class(status=error.status))

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        response = error.get_response()
        return problem_response(response)

    @app.errorhandler(Exception)
    def handle_unexpected_error(_error):
        app.logger.error("Unexpected application error (INTERNAL_ERROR).")
        return problem_response(app.response_class(status=500))
