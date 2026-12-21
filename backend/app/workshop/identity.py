from datetime import timedelta
import re
from secrets import token_urlsafe

from flask import current_app, g, request, session
from flask_login import LoginManager, UserMixin, login_user, logout_user
from flask_session.base import ServerSideSessionInterface
from flask_wtf.csrf import generate_csrf, validate_csrf
import msgspec
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import check_password_hash, generate_password_hash
from wtforms.validators import ValidationError

from ..errors import APIError, PROBLEMS
from .database import now, one, run

IDLE = timedelta(minutes=30)
ABSOLUTE = timedelta(hours=8)
COOKIE = "llmp3_session"


def expire_sessions(connection, at):
    return run(connection, "DELETE FROM web_session WHERE expiry <= :at", at=at.replace(tzinfo=None)).rowcount


def uses_session(path):
    return path.startswith(("/api/v1/auth/", "/api/v1/customer/", "/api/v1/foreman/"))


class PostgresSession(ServerSideSessionInterface):
    ttl = False

    def __init__(self, app, engine):
        self.engine = engine
        super().__init__(app, permanent=False, serialization_format="msgpack")

    def open_session(self, app, req):
        if req.method == "OPTIONS" or not uses_session(req.path):
            return self.session_class(sid=self._generate_sid(self.sid_length), permanent=False)
        sid = req.cookies.get(COOKIE, "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", sid):
            return self.session_class(sid=self._generate_sid(self.sid_length), permanent=False)
        try:
            result = super().open_session(app, req)
        except SQLAlchemyError:
            req.environ["llmp3.session_unavailable"] = True
            return self.session_class(sid=self._generate_sid(self.sid_length), permanent=False)
        result.loaded = result.sid == sid
        return result

    def _retrieve_session_data(self, store_id):
        with self.engine.connect() as conn:
            row = one(conn, "SELECT data FROM web_session WHERE session_id=:id AND expiry>:at",
                      id=store_id, at=now().replace(tzinfo=None))
        if row:
            try:
                return msgspec.msgpack.decode(row.data, type=dict[str, str | int | bool])
            except msgspec.DecodeError:
                return None
        return None

    def _delete_session(self, store_id):
        with self.engine.begin() as conn:
            run(conn, "DELETE FROM web_session WHERE session_id=:id", id=store_id)

    def _delete_expired_sessions(self):
        with self.engine.begin() as conn:
            expire_sessions(conn, now())

    def _upsert_session(self, session_lifetime, value, store_id):
        params = dict(id=store_id, data=msgspec.msgpack.encode(dict(value)),
                      expiry=(now() + session_lifetime).replace(tzinfo=None))
        with self.engine.begin() as conn:
            # An in-flight request may update an existing session, but cannot recreate it after logout.
            if getattr(value, "loaded", False):
                run(conn, """
                    UPDATE web_session SET data=:data, expiry=:expiry
                    WHERE session_id=:id AND expiry > now() AT TIME ZONE 'UTC'
                """, **params)
            else:
                run(conn, "INSERT INTO web_session(session_id,data,expiry) VALUES (:id,:data,:expiry)", **params)

    def regenerate(self, value):
        super().regenerate(value)
        value.loaded = False

    def save_session(self, app, value, response):
        if request.method == "OPTIONS" or not uses_session(request.path):
            return
        try:
            super().save_session(app, value, response)
        except SQLAlchemyError:
            app.logger.warning("Kunne ikke gemme sessionsændringen.")
            code, detail = PROBLEMS[503]
            response.status_code = 503
            response.set_data(app.json.dumps({
                "type": "about:blank", "status": 503, "title": "Service Unavailable", "code": code, "detail": detail,
            }))
            response.content_type = "application/problem+json"


class Actor(UserMixin):
    def __init__(self, row):
        self.id = row.id
        self.role = row.role
        self.version = row.auth_version


def tick():
    return int(now().timestamp())


def absolute_expiry():
    return session["login_at"] + int(ABSOLUTE.total_seconds())


def init_identity(app, engine):
    app.config.update(
        SESSION_COOKIE_NAME=COOKIE, SESSION_COOKIE_PATH="/api/v1", SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=IDLE, WTF_CSRF_SSL_STRICT=False, WTF_CSRF_TIME_LIMIT=int(ABSOLUTE.total_seconds()),
    )
    app.session_interface = PostgresSession(app, engine)
    login = LoginManager(app)

    @login.user_loader
    def load_actor(identifier):
        at = tick()
        if at - session.get("last_at", 0) >= IDLE.total_seconds() or at - session.get("login_at", 0) >= ABSOLUTE.total_seconds():
            session.clear()
            return None
        with engine.connect() as conn:
            row = one(conn, "SELECT id,role,auth_version FROM account WHERE id=:id AND active", id=identifier)
        if not row or session.get("auth_version") != row.auth_version or session.get("role") != row.role:
            session.clear()
            return None
        session["last_at"] = at
        return Actor(row)

    app.extensions["llmp3_dummy_hash"] = generate_password_hash(token_urlsafe(24), method="scrypt")


def verify_change():
    if request.headers.get("Origin") != current_app.config["FRONTEND_ORIGIN"]:
        raise APIError(403)
    try:
        validate_csrf(request.headers.get("X-CSRF-Token"))
    except ValidationError:
        raise APIError(403) from None


def authenticate(engine, username, password):
    with engine.connect() as conn:
        row = one(conn, """
            SELECT id, role, auth_version, password_hash FROM account WHERE username=:name AND active
        """, name=username.casefold())
    matched = check_password_hash(row.password_hash if row else current_app.extensions["llmp3_dummy_hash"], password)
    if not row or not matched:
        raise APIError(401)
    session.clear()
    session["login_at"] = session["last_at"] = tick()
    session["auth_version"] = row.auth_version
    session["role"] = row.role
    current_app.session_interface.regenerate(session)
    login_user(Actor(row), remember=False)
    g.pop("csrf_token", None)
    return {"role": row.role, "csrf": generate_csrf(), "expires_at": absolute_expiry()}


def sign_out():
    logout_user()
    session.clear()
