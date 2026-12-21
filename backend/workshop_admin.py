"""Private demo/test provisioning and explicit administrative commands."""
import argparse
import os
import secrets
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from psycopg import sql
from werkzeug.security import generate_password_hash

from .app.workshop.database import engine_for, now, run

ROOT = Path(__file__).resolve().parents[1]
ROLES = {"migration": "llmp3_migrate", "runtime": "llmp3_app", "cleanup": "llmp3_cleanup"}
KEYS = {"migration": "LLMP3_MIGRATION_URL", "runtime": "APP_DATABASE_URL", "cleanup": "LLMP3_CLEANUP_URL"}
COPENHAGEN = ZoneInfo("Europe/Copenhagen")


def private_write(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as file:
        file.write(data)


def state_dir(mode):
    return Path(os.environ.get("LLMP3_STATE_DIR", ROOT / ".local-db")) / mode


def settings(mode, kind):
    return dotenv_values(state_dir(mode) / f"{kind}.env", interpolate=False)


def bootstrap(mode):
    state = state_dir(mode)
    port = {"demo": 55432, "test": 55433}[mode]
    database = f"llmp3_{mode}"
    if os.name == "nt":
        connection = {
            "host": "127.0.0.1",
            "user": "llmp3_bootstrap",
            "password": (state / "bootstrap-password").read_text(encoding="ascii").strip(),
        }
    else:
        connection = {"host": str(state)}
    with psycopg.connect(dbname="postgres", port=port, autocommit=True, **connection) as conn:
        for kind, role in ROLES.items():
            path = state / f"{kind}.env"
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", [role]).fetchone()
            if exists and path.is_file():
                continue
            if exists or path.exists():
                raise SystemExit("Rolle og lokal fil stemmer ikke overens. Kontrollér projektets private mappe.")
            password = secrets.token_hex(24)
            conn.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
            private_write(path, f"{KEYS[kind]}=postgresql+psycopg://{role}:{password}@127.0.0.1:{port}/{database}\n")
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", [database]).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {} OWNER llmp3_migrate").format(sql.Identifier(database)))
        target = sql.Identifier(database)
        conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(target))
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO llmp3_app,llmp3_cleanup").format(target))


def migrate(mode):
    os.environ["LLMP3_MIGRATION_URL"] = settings(mode, "migration")["LLMP3_MIGRATION_URL"]
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")


def seed(connection, credentials, at, capacity="demo"):
    for identifier, role in (("kunde-a", "customer"), ("kunde-b", "customer"), ("vaerkfoerer", "foreman"), ("vaerkfoerer-vest", "foreman")):
        run(connection, """
            INSERT INTO account(id,username,password_hash,role) VALUES (:id,:id,:hash,:role)
            ON CONFLICT DO NOTHING
        """, id=identifier, hash=generate_password_hash(credentials[identifier], method="scrypt"), role=role)
    for statement in (
        "INSERT INTO workshop VALUES ('centrum','Løft Autoværksted'), ('vest','Vestby Demo')",
        "INSERT INTO customer VALUES ('kunde-a'), ('kunde-b')",
        "INSERT INTO vehicle VALUES ('bil-a','kunde-a','Demobil A'), ('bil-b','kunde-b','Demobil B')",
        "INSERT INTO foreman_scope VALUES ('vaerkfoerer','centrum'), ('vaerkfoerer-vest','vest')",
        "INSERT INTO skill VALUES ('service'), ('daek'), ('diagnose')",
        "INSERT INTO mechanic VALUES ('m1','centrum'), ('m2','centrum'), ('m3','vest')",
        "INSERT INTO mechanic_skill VALUES ('m1','service'), ('m1','daek'), ('m2','service'), ('m2','diagnose'), ('m3','daek')",
    ):
        run(connection, statement + " ON CONFLICT DO NOTHING")
    for topic, title, detail in (
        ("service", "Serviceeftersyn", "Vi tilbyder et almindeligt serviceeftersyn af personbiler."),
        ("daek", "Hjulskifte", "Vi skifter mellem sommerhjul og vinterhjul."),
        ("diagnose", "Indledende fejlsøgning", "Vi kan undersøge en fejl på værkstedet. En diagnose kræver faglig afklaring."),
        ("aabent", "Åbningstider", "Demoværkstedet har åbent mandag til fredag fra kl. 08 til 16."),
        ("vilkaar", "Bookingvilkår", "Tiden er først aftalt efter din accept og vores bekræftelse. Du kan annullere før start."),
    ):
        run(connection, """
            INSERT INTO fact VALUES (:topic,1,:title,:detail,'Løft Autoværksted, syntetisk demokatalog',true)
            ON CONFLICT DO NOTHING
        """, topic=topic, title=title, detail=detail)
    for service, topic, site, duration, price in (
        ("service", "service", "centrum", 60, 89500), ("hjul", "daek", "centrum", 30, 39500),
        ("fejl", "diagnose", "centrum", 45, 64500), ("hjul-vest", "daek", "vest", 30, 39500),
    ):
        run(connection, """
            INSERT INTO service VALUES (:id,:site,:topic,1,:duration,:price,'Fiktiv demopris for den viste ydelse.')
            ON CONFLICT DO NOTHING
        """, id=service, site=site, topic=topic, duration=duration, price=price)
        run(connection, "INSERT INTO service_skill VALUES (:id,:topic) ON CONFLICT DO NOTHING", id=service, topic=topic)
    first = at.astimezone(COPENHAGEN).date()
    mechanics = {"none": (), "one": ("m1",), "two": ("m1", "m2"), "demo": ("m1", "m2", "m3")}[capacity]
    for offset in range(15):
        day = first + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        for mechanic in mechanics:
            start = datetime.combine(day, time(9 if mechanic == "m2" and capacity == "demo" else 8), COPENHAGEN)
            end = datetime.combine(day, time(15 if mechanic == "m2" and capacity == "demo" else 16), COPENHAGEN)
            run(connection, "INSERT INTO shift VALUES (:id,:start,:end) ON CONFLICT DO NOTHING", id=mechanic, start=start, end=end)


def retention(connection, at, clean_sessions):
    bookings = run(connection, """
        DELETE FROM booking USING proposal p WHERE p.id=booking.proposal_id
        AND coalesce(booking.cancelled_at,p.ends_at) <= :cutoff
    """, cutoff=at - timedelta(days=7)).rowcount
    proposals = run(connection, """
        DELETE FROM proposal p WHERE expires_at <= :at
        AND NOT EXISTS (SELECT 1 FROM booking b WHERE b.proposal_id=p.id)
    """, at=at).rowcount
    events = run(connection, "DELETE FROM event WHERE occurred_at <= :cutoff", cutoff=at - timedelta(days=30)).rowcount
    sessions = clean_sessions(connection, at)
    return {"bookings": bookings, "proposals": proposals, "events": events, "sessions": sessions}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["bootstrap", "migrate", "seed", "retention", "release"])
    parser.add_argument("mode", choices=["demo", "test"], nargs="?", default="demo")
    parser.add_argument("--approver")
    parser.add_argument("--before")
    parser.add_argument("--after")
    parser.add_argument("--outcome", choices=["approved","rejected"])
    args = parser.parse_args()
    if args.command == "bootstrap":
        return bootstrap(args.mode)
    if args.command == "migrate":
        return migrate(args.mode)
    kind = "cleanup" if args.command == "retention" else "migration"
    engine = engine_for(settings(args.mode, kind)[KEYS[kind]], ROLES[kind])
    with engine.begin() as conn:
        if args.command == "seed":
            path = state_dir(args.mode) / "demo-login.env"
            if not path.exists():
                private_write(path, "".join(f"{name}={secrets.token_urlsafe(16)}\n" for name in (
                    "kunde-a", "kunde-b", "vaerkfoerer", "vaerkfoerer-vest"
                )))
            seed(conn, dotenv_values(path, interpolate=False), now())
            print(f"Syntetiske logins ligger i {path}")
        elif args.command == "retention":
            from .app.workshop.identity import expire_sessions
            print(retention(conn, now(), expire_sessions))
        else:
            if not all((args.approver, args.before, args.after, args.outcome)):
                parser.error("Frigivelse kræver faktisk godkender, før- og efterversion samt udfald.")
            run(conn, """
                INSERT INTO release_record(approver,previous_version,next_version,outcome)
                VALUES (:approver,:before,:after,:outcome)
            """, approver=args.approver, before=args.before, after=args.after, outcome=args.outcome)
    engine.dispose()


if __name__ == "__main__":
    main()
