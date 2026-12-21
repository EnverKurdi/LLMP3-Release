from datetime import UTC, datetime

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

RELEASE = "demo-i10.1"


def local_url(value, role):
    try:
        url = make_url(value or "")
        if (
            url.drivername != "postgresql+psycopg" or url.host != "127.0.0.1"
            or url.username != role or url.database not in {"llmp3_demo", "llmp3_test"}
            or not url.port or not url.password or url.query
        ):
            raise ValueError
        return url
    except Exception:
        raise ValueError("Ugyldig forbindelse til projektets lokale PostgreSQL.") from None


def engine_options():
    return dict(
        hide_parameters=True, pool_size=4, max_overflow=4,
        pool_timeout=2, pool_pre_ping=True,
        connect_args={"connect_timeout": 2, "options": "-c statement_timeout=3000 -c lock_timeout=1500 -c timezone=UTC"},
    )


def engine_for(value, role):
    return create_engine(local_url(value, role), **engine_options())


def now():
    return datetime.now(UTC)


def run(connection, sql, **params):
    return connection.execute(text(sql), params)


def one(connection, sql, **params):
    return run(connection, sql, **params).mappings().one_or_none()


def rows(connection, sql, **params):
    return run(connection, sql, **params).mappings().all()


def record(connection, actor, kind, at, booking=None, outcome="ok"):
    run(connection, """
        INSERT INTO event(actor,booking_ref,occurred_at,version,kind,outcome)
        VALUES (:actor,:booking,:at,:version,:kind,:outcome)
    """, actor=actor, booking=booking, at=at, version=RELEASE, kind=kind, outcome=outcome)
