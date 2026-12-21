from datetime import UTC, date, datetime
from typing import Annotated
from .conversation import Context

from flask import Blueprint, g, jsonify, request
from flask_login import current_user
from flask_wtf.csrf import generate_csrf
from pydantic import StrictBool, StringConstraints
from sqlalchemy.exc import SQLAlchemyError

from ..errors import APIError
from ..security.access import authenticated_endpoint, public_endpoint
from ..security.validation import StrictModel, validate_json
from . import booking, catalog, foreman, planning
from .database import now, rows
from .dialogue import Dialogue, LocalTopics, lookup_with
from .identity import absolute_expiry, authenticate, sign_out, verify_change
from .lmstudio import LMStudioTopics
from .robustness import LIMITS, enable_limits, scope

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=50, pattern=r"^[a-zA-Z0-9-]+$")]


class Credentials(StrictModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=160)]


class ProposalInput(StrictModel):
    vehicle: Identifier
    service: Identifier
    start: Annotated[str, StringConstraints(min_length=20, max_length=40)]


class AcceptInput(StrictModel):
    proposal: Identifier
    version: Identifier
    accept: StrictBool


class Empty(StrictModel):
    pass


class Question(StrictModel):
    thinking: StrictBool = False
    context: Context | None = None
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def register_workshop(app, engine):
    bp = Blueprint("workshop", __name__, url_prefix="/api/v1")
    model = LMStudioTopics() if app.config["LLM_MODE"] == "lmstudio" else None
    dialogue = Dialogue(LocalTopics(), lookup_with(engine), model=model, mode=app.config["CHAT_MODE"])

    @app.before_request
    def check_workshop_requests():
        if request.blueprint != bp.name or request.method == "OPTIONS":
            return
        if request.environ.get("llmp3.session_unavailable"):
            raise APIError(503)
        view = app.view_functions[request.endpoint]
        if getattr(view, "required_role", None):
            g.llmp3_actor = current_user.id
        if request.method == "POST" and request.path != "/api/v1/chat":
            verify_change()

    limiter = enable_limits(app, engine)

    @app.errorhandler(SQLAlchemyError)
    def database_failure(_error):
        app.logger.warning("Den lokale databaseoperation kunne ikke afsluttes.")
        return app.handle_user_exception(APIError(503))

    @bp.get("/catalog")
    @public_endpoint
    def get_catalog():
        with engine.connect() as conn:
            return {"services": catalog.services(conn)}

    @bp.post("/chat")
    @public_endpoint
    @limiter.limit(LIMITS["chat"])
    def chat():
        args = validate_json(Question)
        return dialogue.answer(args.question, scope(), args.context, args.thinking if "thinking" in args.model_fields_set else None)

    @bp.get("/auth/csrf")
    @public_endpoint
    def csrf():
        if request.headers.get("Origin") != app.config["FRONTEND_ORIGIN"]:
            raise APIError(403)
        if request.cookies and current_user.is_authenticated:
            role = current_user.role
        else:
            role = None
        return {"csrf": generate_csrf(), "role": role, "expires_at": absolute_expiry() if role else None}

    @bp.post("/auth/login")
    @public_endpoint
    @limiter.limit(LIMITS["login"])
    def login():
        args = validate_json(Credentials)
        return authenticate(engine, args.username, args.password)

    @bp.post("/auth/logout")
    @authenticated_endpoint("authenticated")
    def logout():
        validate_json(Empty)
        sign_out()
        return {"status": "signed_out"}

    @bp.get("/customer/vehicles")
    @authenticated_endpoint("customer")
    def vehicles():
        with engine.connect() as conn:
            return {"vehicles": [dict(row) for row in rows(conn, """
                SELECT id,label FROM vehicle WHERE customer_id=:owner ORDER BY label
            """, owner=current_user.id)]}

    @bp.get("/customer/slots")
    @authenticated_endpoint("customer")
    def available_slots():
        if set(request.args) != {"service", "date"} or any(len(request.args.getlist(k)) != 1 for k in request.args):
            raise APIError(422)
        try:
            day = date.fromisoformat(request.args["date"])
            if day.isoformat() != request.args["date"]:
                raise ValueError
        except ValueError:
            raise APIError(422) from None
        with engine.connect() as conn:
            service = catalog.terms_for(conn, request.args["service"])
            if service is None:
                raise APIError(404)
            return {"slots": planning.slots(conn, service, day, now())}

    @bp.post("/customer/proposals")
    @authenticated_endpoint("customer")
    @limiter.limit(LIMITS["proposal"])
    def propose():
        args = validate_json(ProposalInput)
        try:
            start = datetime.fromisoformat(args.start)
            if start.utcoffset() is None:
                raise ValueError
            start = start.astimezone(UTC)
        except (ValueError, OverflowError):
            raise APIError(422) from None
        with engine.begin() as conn:
            result = booking.new_proposal(conn, current_user.id, args.vehicle, args.service, start)
        return jsonify(result), 201

    @bp.post("/customer/bookings")
    @authenticated_endpoint("customer")
    @limiter.limit(LIMITS["accept"])
    def accept():
        args = validate_json(AcceptInput)
        if args.accept is not True:
            raise APIError(422)
        with engine.begin() as conn:
            result = booking.confirm(conn, current_user.id, args.proposal, args.version)
        return result

    @bp.get("/customer/bookings")
    @authenticated_endpoint("customer")
    def bookings():
        with engine.connect() as conn:
            return {"bookings": booking.by_owner(conn, current_user.id)}

    @bp.post("/customer/bookings/<uuid:ref>/cancel")
    @authenticated_endpoint("customer")
    def cancel(ref):
        validate_json(Empty)
        with engine.begin() as conn:
            result = booking.cancel(conn, current_user.id, str(ref))
        return result

    @bp.get("/foreman/bookings")
    @authenticated_endpoint("foreman")
    def foreman_list():
        with engine.connect() as conn:
            return {"bookings": foreman.overview(conn, current_user.id)}

    @bp.post("/foreman/bookings/<uuid:ref>/work-order")
    @authenticated_endpoint("foreman")
    def work_order(ref):
        validate_json(Empty)
        with engine.begin() as conn:
            result = foreman.create_order(conn, current_user.id, str(ref))
        return result

    app.register_blueprint(bp)
