"""Normal component and integration cases. Explicit opt-in for the private test cluster."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
from secrets import token_urlsafe
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.exc import IntegrityError

from backend.app import create_app
from backend.app.workshop.database import engine_for, now, one, run
from backend.app.workshop.dialogue import Dialogue, LocalTopics
from backend.app.workshop.identity import expire_sessions
from backend.workshop_admin import retention, seed, settings

ORIGIN = "https://localhost:8443"
BASE = "https://localhost:9443"
TZ = ZoneInfo("Europe/Copenhagen")
pytestmark = pytest.mark.skipif(
    os.environ.get("LLMP3_FUNCTIONAL") != "1", reason="Start og migrér den private testdatabase, og sæt LLMP3_FUNCTIONAL=1."
)


@pytest.fixture
def database():
    url = settings("test", "migration")["LLMP3_MIGRATION_URL"]
    engine = engine_for(url, "llmp3_migrate")
    with engine.begin() as conn:
        assert run(conn, "SELECT current_database()").scalar_one() == "llmp3_test"
        run(conn, "TRUNCATE workshop,account,skill,fact,event,release_record,web_session CASCADE")
    yield engine
    engine.dispose()


@pytest.fixture
def make_demo(database, isolated_environment):
    def make(capacity="demo"):
        users = {user: token_urlsafe(16) for user in ("kunde-a", "kunde-b", "vaerkfoerer", "vaerkfoerer-vest")}
        with database.begin() as conn:
            seed(conn, users, now(), capacity)
        app = create_app({"DATABASE_URL": settings("test", "runtime")["APP_DATABASE_URL"]})
        return app, users
    return make


def call(client, method, path, body=None, csrf=None):
    headers = {"Origin": ORIGIN}
    if csrf:
        headers["X-CSRF-Token"] = csrf
    return client.open("/api/v1" + path, base_url=BASE, method=method, headers=headers, json=body)


def login(app, users, user):
    client = app.test_client()
    preflight = call(client, "GET", "/auth/csrf")
    response = call(client, "POST", "/auth/login", {"username": user, "password": users[user]}, preflight.json["csrf"])
    assert response.status_code == 200, response.json
    return client, response.json["csrf"]


def workday():
    day = now().astimezone(TZ).date() + timedelta(days=1)
    while day.weekday() > 4:
        day += timedelta(days=1)
    return day.isoformat()


def proposal(client, csrf, vehicle="bil-a", service="service", start=None):
    if start is None:
        times = call(client, "GET", f"/customer/slots?service={service}&date={workday()}")
        assert times.status_code == 200, times.json
        start = times.json["slots"][-1]["start"]
    result = call(client, "POST", "/customer/proposals", {"vehicle": vehicle, "service": service, "start": start}, csrf)
    assert result.status_code == 201, result.json
    return result.json


def accept(client, csrf, draft):
    return call(client, "POST", "/customer/bookings",
                {"proposal": draft["id"], "version": draft["version"], "accept": True}, csrf)


def test_migration_and_idempotent_seed(database, make_demo):
    _, users = make_demo()
    with database.begin() as conn:
        seed(conn, users, now())
        result = one(conn, """
            SELECT (SELECT count(*) FROM account) AS users, (SELECT count(*) FROM vehicle) AS vehicles,
                   (SELECT count(*) FROM fact) AS facts
        """)
        assert tuple(result.values()) == (4, 2, 5)
    app_engine = engine_for(settings("test", "runtime")["APP_DATABASE_URL"], "llmp3_app")
    with app_engine.connect() as conn:
        rights = one(conn, """
            SELECT has_schema_privilege(current_user,'public','CREATE') AS ddl,
            has_table_privilege(current_user,'event','INSERT') AS adds_event,
            has_table_privilege(current_user,'event','DELETE') AS removes_event,
            has_table_privilege(current_user,'event','UPDATE') AS changes_event
        """)
        assert tuple(rights.values()) == (False, True, False, False)
    app_engine.dispose()


def test_session_and_public_catalog(make_demo):
    app, users = make_demo()
    client = app.test_client()
    catalog = call(client, "GET", "/catalog")
    assert len(catalog.json["services"]) == 4
    assert catalog.json["services"][0]["source"] and catalog.json["services"][0]["version"] == 1
    assert catalog.headers.get("Access-Control-Allow-Credentials") is None
    client, csrf = login(app, users, "kunde-a")
    signed_in = call(client, "GET", "/auth/csrf")
    assert signed_in.headers["Access-Control-Allow-Credentials"] == "true"
    assert signed_in.json["role"] == "customer"
    assert call(client, "GET", "/customer/vehicles").json == {"vehicles": [{"id": "bil-a", "label": "Demobil A"}]}
    assert call(client, "POST", "/auth/logout", {}, csrf).status_code == 200
    assert call(client, "GET", "/auth/csrf").json["role"] is None


def test_customer_and_foreman_journeys(database, make_demo):
    app, users = make_demo()
    customer, token = login(app, users, "kunde-a")
    draft = proposal(customer, token)
    expires = datetime.fromisoformat(draft["expires"])
    assert timedelta(0) < expires - now() <= timedelta(minutes=15)
    with database.connect() as conn:
        assert run(conn, "SELECT count(*) FROM reservation").scalar_one() == 0
    confirmed = accept(customer, token, draft)
    assert confirmed.status_code == 200, confirmed.json
    booking = confirmed.json
    reference = booking["reference"]
    assert accept(customer, token, draft).json["reference"] == reference
    assert call(customer, "GET", "/customer/bookings").json["bookings"][0]["status"] == "confirmed"

    foreman, foreman_token = login(app, users, "vaerkfoerer")
    site = call(foreman, "GET", "/foreman/bookings").json["bookings"]
    assert site[0]["reference"] == reference
    order = call(foreman, "POST", f"/foreman/bookings/{reference}/work-order", {}, foreman_token)
    assert order.status_code == 200, order.json
    assert order.json["work_order"]
    assert call(customer, "POST", f"/customer/bookings/{reference}/cancel", {}, token).json["status"] == "cancelled"
    assert draft["start"] in {
        slot["start"] for slot in call(customer, "GET", f"/customer/slots?service=service&date={workday()}").json["slots"]
    }
    with database.connect() as conn:
        assert run(conn, "SELECT NOT active FROM reservation WHERE booking_id=:ref", ref=reference).scalar_one()
        assert run(conn, "SELECT cancelled_at IS NOT NULL FROM work_order WHERE booking_id=:ref", ref=reference).scalar_one()
        assert set(run(conn, "SELECT kind FROM event WHERE booking_ref=:ref", ref=reference).scalars()) == {
            "booking", "cancellation", "work_order"
        }


@pytest.mark.parametrize(("capacity", "expected"), [("one", [200, 409]), ("two", [200, 200])])
def test_two_customers_choose_same_time(make_demo, capacity, expected):
    app, users = make_demo(capacity)
    a, token_a = login(app, users, "kunde-a")
    b, token_b = login(app, users, "kunde-b")
    draft_a = proposal(a, token_a)
    draft_b = proposal(b, token_b, vehicle="bil-b", start=draft_a["start"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(accept, a, token_a, draft_a)
        second = pool.submit(accept, b, token_b, draft_b)
        assert sorted([first.result().status_code, second.result().status_code]) == expected


def test_no_capacity_and_chat(make_demo):
    app, users = make_demo("none")
    customer, _ = login(app, users, "kunde-a")
    assert call(customer, "GET", f"/customer/slots?service=service&date={workday()}").json == {"slots": []}
    visitor = app.test_client()
    reply = call(visitor, "POST", "/chat", {"question": "Hvad er jeres åbningstider?"})
    assert reply.json["fact"]["topic"] == "aabent"
    assert "message" in call(visitor, "POST", "/chat", {"question": "Kan I reparere min radio?"}).json


def test_model_adaptor_and_unavailable_lookup():
    def unavailable(_topic):
        raise OSError("synthetic catalogue failure")
    service = Dialogue(LocalTopics(), unavailable)
    try:
        assert "message" in service.answer("Hvornår har værkstedet åbent?", "test")
    finally:
        service.pool.shutdown()


def test_retention_and_evidence_lifetime(database, make_demo):
    app, users = make_demo()
    client, token = login(app, users, "kunde-a")
    book = accept(client, token, proposal(client, token)).json
    call(client, "POST", f"/customer/bookings/{book['reference']}/cancel", {}, token)
    proposal(client, token)
    at = now()
    cleanup_engine = engine_for(settings("test", "cleanup")["LLMP3_CLEANUP_URL"], "llmp3_cleanup")
    with cleanup_engine.begin() as conn:
        summary = retention(conn, at + timedelta(days=8), expire_sessions)
        assert summary == {"bookings": 1, "proposals": 2, "events": 0, "sessions": 1}
        assert not any(retention(conn, at + timedelta(days=8), expire_sessions).values())
        assert retention(conn, at + timedelta(days=31), expire_sessions)["events"] == 2
    cleanup_engine.dispose()


def test_reservations_cannot_overlap_on_same_mechanic(database, make_demo):
    app, users = make_demo("two")
    first, first_token = login(app, users, "kunde-a")
    second, second_token = login(app, users, "kunde-b")
    draft = proposal(first, first_token)
    bookings = (
        accept(first, first_token, draft).json,
        accept(second, second_token, proposal(second, second_token, vehicle="bil-b", start=draft["start"])).json,
    )
    with database.begin() as conn:
        mechanic = run(conn, "SELECT mechanic_id FROM reservation WHERE booking_id=:ref", ref=bookings[0]["reference"]).scalar_one()
        with pytest.raises(IntegrityError) as error, conn.begin_nested():
            run(conn, "UPDATE reservation SET mechanic_id=:mech WHERE booking_id=:ref", mech=mechanic, ref=bookings[1]["reference"])
        assert error.value.orig.sqlstate == "23P01"
