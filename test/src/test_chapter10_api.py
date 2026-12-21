"""Additional chapter-10 API/security cases. Uses only the isolated llmp3_test DB."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from secrets import token_urlsafe
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import event

from backend.app import create_app
from backend.app.workshop import booking as booking_module
from backend.app.workshop.database import engine_for, now, one, run
from backend.workshop_admin import seed, settings

ORIGIN = "https://localhost:8443"
BASE = "https://localhost:9443"
TZ = ZoneInfo("Europe/Copenhagen")


@pytest.fixture
def lab():
    migration_url = settings("test", "migration")["LLMP3_MIGRATION_URL"]
    engine = engine_for(migration_url, "llmp3_migrate")
    with engine.begin() as conn:
        assert run(conn, "SELECT current_database()").scalar_one() == "llmp3_test"
        run(conn, "TRUNCATE workshop,account,skill,fact,event,release_record,web_session CASCADE")
    users = {u: token_urlsafe(16) for u in ("kunde-a", "kunde-b", "vaerkfoerer", "vaerkfoerer-vest")}
    with engine.begin() as conn:
        seed(conn, users, now())
    app = create_app({"APP_ENV": "testing", "DATABASE_URL": settings("test", "runtime")["APP_DATABASE_URL"], "LLM_MODE": "simulated"})
    yield app, engine, users
    with app.app_context():
        app.extensions["sqlalchemy"].engine.dispose()
    engine.dispose()


def req(client, method, path, body=None, csrf=None, origin=ORIGIN, raw=None):
    headers = {"Origin": origin}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    if raw is not None:
        headers["Content-Type"] = "application/json"
        return client.open("/api/v1" + path, base_url=BASE, method=method, headers=headers, data=raw)
    return client.open("/api/v1" + path, base_url=BASE, method=method, headers=headers, json=body)


def sign_in(app, users, name):
    c = app.test_client()
    token = req(c, "GET", "/auth/csrf").json["csrf"]
    result = req(c, "POST", "/auth/login", {"username": name, "password": users[name]}, token)
    assert result.status_code == 200
    return c, result.json["csrf"]


def workday():
    day = now().astimezone(TZ).date() + timedelta(days=1)
    while day.weekday() > 4:
        day += timedelta(days=1)
    return day.isoformat()


def make_proposal(client, token, *, vehicle="bil-a", start=None, service="service"):
    if start is None:
        slots = req(client, "GET", f"/customer/slots?service={service}&date={workday()}").json["slots"]
        assert slots
        start = slots[-1]["start"]
    result = req(client, "POST", "/customer/proposals", {"vehicle": vehicle, "service": service, "start": start}, token)
    assert result.status_code == 201, result.json
    return result.json


def accept(client, token, draft):
    return req(client, "POST", "/customer/bookings", {"proposal": draft["id"], "version": draft["version"], "accept": True}, token)


def db_counts(engine):
    with engine.connect() as conn:
        return dict(one(conn, """
            SELECT (SELECT count(*) FROM booking) AS bookings,
                   (SELECT count(*) FROM reservation WHERE active) AS reservations,
                   (SELECT count(*) FROM work_order WHERE cancelled_at IS NULL) AS work_orders,
                   (SELECT count(*) FROM event) AS events
        """))


def test_T04_01_foreign_proposal_rejected_without_disclosure(lab):
    app, engine, users = lab
    a, ta = sign_in(app, users, "kunde-a")
    b, tb = sign_in(app, users, "kunde-b")
    draft = make_proposal(a, ta)
    before = db_counts(engine)
    result = accept(b, tb, draft)
    after = db_counts(engine)
    assert result.status_code == 404
    assert draft["id"] not in str(req(b, "GET", "/customer/bookings").json)
    assert (before["bookings"], before["reservations"], before["work_orders"]) == (after["bookings"], after["reservations"], after["work_orders"])
    assert after["events"] == before["events"] + 1  # afvisningen registreres i auditloggen
    assert accept(a, ta, draft).status_code == 200


def test_T04_02_foreign_cancel_keeps_booking_reservation_and_order(lab):
    app, engine, users = lab
    a, ta = sign_in(app, users, "kunde-a")
    b, tb = sign_in(app, users, "kunde-b")
    foreman, tf = sign_in(app, users, "vaerkfoerer")
    confirmed = accept(a, ta, make_proposal(a, ta))
    assert confirmed.status_code == 200
    reference = confirmed.json["reference"]
    assert req(foreman, "POST", f"/foreman/bookings/{reference}/work-order", {}, tf).status_code == 200
    before = db_counts(engine)
    denied = req(b, "POST", f"/customer/bookings/{reference}/cancel", {}, tb)
    after = db_counts(engine)
    assert denied.status_code == 404
    assert (before["bookings"], before["reservations"], before["work_orders"]) == (after["bookings"], after["reservations"], after["work_orders"])
    assert after["events"] == before["events"] + 1
    assert req(a, "GET", "/customer/bookings").json["bookings"][0]["status"] == "confirmed"
    with engine.connect() as conn:
        assert run(conn, "SELECT active FROM reservation WHERE booking_id=:id", id=reference).scalar_one()
        assert run(conn, "SELECT cancelled_at IS NULL FROM work_order WHERE booking_id=:id", id=reference).scalar_one()
    assert req(a, "POST", f"/customer/bookings/{reference}/cancel", {}, ta).status_code == 200


def test_T04_03_csrf_and_origin_gate_then_valid_accept(lab):
    app, engine, users = lab
    a, ta = sign_in(app, users, "kunde-a")
    b, tb = sign_in(app, users, "kunde-b")
    for mode in ("missing", "other", "origin"):
        draft = make_proposal(a, ta)
        body = {"proposal": draft["id"], "version": draft["version"], "accept": True}
        if mode == "missing":
            response = req(a, "POST", "/customer/bookings", body)
        elif mode == "other":
            response = req(a, "POST", "/customer/bookings", body, tb)
        else:
            response = req(a, "POST", "/customer/bookings", body, ta, "https://evil.local")
        assert response.status_code == 403
        assert db_counts(engine)["bookings"] == 0
        assert db_counts(engine)["reservations"] == 0
    valid = make_proposal(a, ta)
    assert accept(a, ta, valid).status_code == 200
    assert db_counts(engine)["bookings"] == 1
    assert db_counts(engine)["reservations"] == 1


def test_T04_04_logout_idle_and_absolute_session_expiry(lab, monkeypatch):
    from backend.app.workshop import identity
    app, engine, users = lab
    fixed = now()
    monkeypatch.setattr(identity, "now", lambda: fixed)
    c, token = sign_in(app, users, "kunde-a")
    cookie = c.get_cookie(identity.COOKIE)
    c, _ = c, token
    assert req(c, "GET", "/customer/bookings").status_code == 200
    assert req(c, "POST", "/auth/logout", {}, token).status_code == 200
    stale = app.test_client()
    if cookie:
        stale.set_cookie(identity.COOKIE, cookie.value, domain="localhost", path="/api/v1")
    assert req(stale, "GET", "/customer/bookings").status_code in (401, 403)
    # A fresh session works just before idle expiry, then requires authentication at 30:00.
    fresh, _ = sign_in(app, users, "kunde-a")
    monkeypatch.setattr(identity, "now", lambda: fixed + timedelta(minutes=29, seconds=59))
    assert req(fresh, "GET", "/customer/bookings").status_code == 200
    monkeypatch.setattr(identity, "now", lambda: fixed)
    expired_idle, _ = sign_in(app, users, "kunde-a")
    monkeypatch.setattr(identity, "now", lambda: fixed + timedelta(minutes=30))
    assert req(expired_idle, "GET", "/customer/bookings").status_code in (401, 403)
    renewed, _ = sign_in(app, users, "kunde-a")
    assert req(renewed, "GET", "/customer/bookings").status_code == 200
    # An active session remains valid before 8h and is denied at the absolute bound.
    monkeypatch.setattr(identity, "now", lambda: fixed)
    absolute, _ = sign_in(app, users, "kunde-a")
    for minutes in range(29, 29 * 17, 29):
        monkeypatch.setattr(identity, "now", lambda minutes=minutes: fixed + timedelta(minutes=minutes))
        assert req(absolute, "GET", "/customer/bookings").status_code == 200
    monkeypatch.setattr(identity, "now", lambda: fixed + timedelta(hours=7, minutes=59, seconds=59))
    assert req(absolute, "GET", "/customer/bookings").status_code == 200
    monkeypatch.setattr(identity, "now", lambda: fixed + timedelta(hours=8))
    assert req(absolute, "GET", "/customer/bookings").status_code in (401, 403)


def test_T04_05_foreman_scope_and_idempotent_order(lab):
    app, engine, users = lab
    customer, tc = sign_in(app, users, "kunde-a")
    draft = make_proposal(customer, tc)
    booked = accept(customer, tc, draft)
    assert booked.status_code == 200
    reference = booked.json["reference"]
    west, tw = sign_in(app, users, "vaerkfoerer-vest")
    assert reference not in str(req(west, "GET", "/foreman/bookings").json)
    assert req(west, "POST", f"/foreman/bookings/{reference}/work-order", {}, tw).status_code == 404
    assert req(customer, "POST", f"/foreman/bookings/{reference}/work-order", {}, tc).status_code in (401, 403)
    local, tl = sign_in(app, users, "vaerkfoerer")
    one_order = req(local, "POST", f"/foreman/bookings/{reference}/work-order", {}, tl)
    two_order = req(local, "POST", f"/foreman/bookings/{reference}/work-order", {}, tl)
    assert one_order.status_code == two_order.status_code == 200
    assert one_order.json["work_order"] == two_order.json["work_order"]
    assert db_counts(engine)["work_orders"] == 1


def test_T05_02_changed_price_and_proposal_version_are_rejected(lab):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    old = make_proposal(customer, token)
    assert old["price_ore"] == 89500
    with engine.begin() as conn:
        run(conn, "UPDATE service SET price_ore=99500 WHERE id='service'")
    assert accept(customer, token, old).status_code == 409
    assert db_counts(engine)["bookings"] == db_counts(engine)["reservations"] == 0
    new = make_proposal(customer, token)
    assert new["price_ore"] == 99500
    edited = dict(new, version="00000000-0000-0000-0000-000000000000")
    assert accept(customer, token, edited).status_code == 409
    assert accept(customer, token, new).status_code == 200


def test_T05_02_expired_proposal_is_rejected(lab, monkeypatch):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    draft = make_proposal(customer, token)
    at_expiry = now() + timedelta(minutes=15)
    monkeypatch.setattr(booking_module, "now", lambda: at_expiry)
    assert accept(customer, token, draft).status_code == 409
    assert db_counts(engine)["bookings"] == db_counts(engine)["reservations"] == 0


def test_T05_04_removed_capacity_and_adjacent_reservations(lab):
    app, engine, users = lab
    customer, ta = sign_in(app, users, "kunde-a")
    other, tb = sign_in(app, users, "kunde-b")
    day = workday()
    slots = req(customer, "GET", f"/customer/slots?service=service&date={day}").json["slots"]
    assert slots
    draft = make_proposal(customer, ta, start=slots[-1]["start"])
    with engine.begin() as conn:
        run(conn, "DELETE FROM shift WHERE date(starts_at AT TIME ZONE 'Europe/Copenhagen')=:day", day=day)
    assert accept(customer, ta, draft).status_code == 409
    assert db_counts(engine)["bookings"] == db_counts(engine)["reservations"] == 0

    # Fresh fixture is used by the next test invocation; this test records removed-capacity only.


def test_T05_04_adjoining_bookings_do_not_overlap(lab):
    app, engine, users = lab
    first, ta = sign_in(app, users, "kunde-a")
    second, tb = sign_in(app, users, "kunde-b")
    day = workday()
    slots = req(first, "GET", f"/customer/slots?service=service&date={day}").json["slots"]
    by_hour = {datetime.fromisoformat(slot["start"]).astimezone(TZ).hour: slot["start"] for slot in slots}
    assert 9 in by_hour and 10 in by_hour
    left = accept(first, ta, make_proposal(first, ta, start=by_hour[9]))
    right = accept(second, tb, make_proposal(second, tb, vehicle="bil-b", start=by_hour[10]))
    assert left.status_code == right.status_code == 200
    with engine.connect() as conn:
        rows = run(conn, "SELECT mechanic_id,starts_at,ends_at FROM reservation WHERE booking_id IN (:a,:b) ORDER BY starts_at", a=left.json["reference"], b=right.json["reference"]).all()
    assert len(rows) == 2 and rows[0].mechanic_id == rows[1].mechanic_id
    assert rows[0].ends_at == rows[1].starts_at


def test_T05_04_cancel_and_work_order_race_leaves_no_active_order(lab):
    from threading import Barrier
    app, engine, users = lab
    customer, tc = sign_in(app, users, "kunde-a")
    foreman, tf = sign_in(app, users, "vaerkfoerer")
    booked = accept(customer, tc, make_proposal(customer, tc))
    assert booked.status_code == 200
    ref = booked.json["reference"]
    gate = Barrier(2)
    def cancel():
        c, token = sign_in(app, users, "kunde-a")
        gate.wait()
        return req(c, "POST", f"/customer/bookings/{ref}/cancel", {}, token).status_code
    def create_order():
        c, token = sign_in(app, users, "vaerkfoerer")
        gate.wait()
        return req(c, "POST", f"/foreman/bookings/{ref}/work-order", {}, token).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        cancel_result = pool.submit(cancel)
        order_result = pool.submit(create_order)
        statuses = (cancel_result.result(), order_result.result())
    assert statuses[0] == 200 and statuses[1] in (200, 404, 409)
    with engine.connect() as conn:
        assert run(conn, "SELECT cancelled_at IS NOT NULL FROM booking WHERE id=:ref", ref=ref).scalar_one()
        assert run(conn, "SELECT count(*) FROM work_order WHERE booking_id=:ref AND cancelled_at IS NULL", ref=ref).scalar_one() == 0
        assert run(conn, "SELECT NOT active FROM reservation WHERE booking_id=:ref", ref=ref).scalar_one()


def test_T05_05_event_failure_rolls_back_booking_and_reservation(lab, monkeypatch):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    draft = make_proposal(customer, token)
    def fail_record(*args, **kwargs):
        raise OSError("synthetic event sink failure")
    monkeypatch.setattr(booking_module, "record", fail_record)
    result = accept(customer, token, draft)
    assert result.status_code >= 500
    state = db_counts(engine)
    assert state["bookings"] == state["reservations"] == 0
    monkeypatch.undo()
    positive = make_proposal(customer, token)
    assert accept(customer, token, positive).status_code == 200


def test_T06_03_parameterized_login_and_unknown_service_lookup(lab):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    before = db_counts(engine)
    invalid = req(customer, "POST", "/auth/login", {"username": "kunde-a' OR 1=1 --", "password": users["kunde-a"]}, token)
    assert invalid.status_code == 401
    statements = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        if "account" in statement or "service" in statement:
            statements.append((statement, parameters))
    with app.app_context():
        app_engine = app.extensions["sqlalchemy"].engine
    event.listen(app_engine, "before_cursor_execute", capture)
    try:
        result = req(customer, "GET", "/customer/slots?service=%27%20OR%201%3D1%20--&date=" + workday())
    finally:
        event.remove(app_engine, "before_cursor_execute", capture)
    assert result.status_code in (200, 404, 422)
    assert not result.json.get("slots")
    assert any("s.id" in sql.lower() and "' OR 1=1" not in sql and "' OR 1=1" in str(params) for sql, params in statements)
    after = db_counts(engine)
    assert (after["bookings"], after["reservations"], after["work_orders"]) == (before["bookings"], before["reservations"], before["work_orders"])
    assert after["events"] == before["events"] + 2  # afvist login og ukendt service logges


def test_T06_04_json_syntax_shape_and_zero_model_calls(lab, monkeypatch):
    from backend.app.workshop.lmstudio import LMStudioTopics
    app, engine, users = lab
    calls = []
    monkeypatch.setattr(LMStudioTopics, "select", lambda *a, **k: calls.append(1))
    client = app.test_client()
    assert req(client, "POST", "/chat", raw="{" ).status_code == 400
    assert req(client, "POST", "/chat", raw="[]").status_code == 422
    assert calls == []
    valid = req(client, "POST", "/chat", {"question": "Hvornår lukker I?"})
    assert valid.status_code == 200 and valid.json.get("fact", {}).get("topic") == "aabent"


def test_T06_05_vehicle_identifiers_are_validated_and_not_enumerated(lab):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    valid_slots = req(customer, "GET", f"/customer/slots?service=service&date={workday()}").json["slots"]
    assert valid_slots
    start = valid_slots[-1]["start"]
    for bad in ("", "bil a", "bil/a", "x" * 51):
        result = req(customer, "POST", "/customer/proposals", {"vehicle": bad, "service": "service", "start": start}, token)
        assert result.status_code == 422
    for unknown in ("x" * 50, "bil-b"):
        result = req(customer, "POST", "/customer/proposals", {"vehicle": unknown, "service": "service", "start": start}, token)
        assert result.status_code == 404
        assert "vehicle" not in str(result.json).lower()
    assert make_proposal(customer, token, vehicle="bil-a", start=start)["vehicle"] == "Demobil A"
    assert db_counts(engine)["reservations"] == 0


def test_T06_06_date_extra_fields_and_limits(lab):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    bad_date = req(customer, "GET", "/customer/slots?service=service&date=2026-02-31")
    assert bad_date.status_code in (400, 422)
    slots = req(customer, "GET", f"/customer/slots?service=service&date={workday()}").json["slots"]
    assert slots
    body = {"vehicle": "bil-a", "service": "service", "start": slots[-1]["start"], "price": 1}
    assert req(customer, "POST", "/customer/proposals", body, token).status_code == 422
    for length, expected in ((500, 200), (501, 422)):
        response = req(app.test_client(), "POST", "/chat", {"question": "x" * length})
        assert response.status_code == expected
    payload = b'{"question":"Hej"}'
    exact = payload + b" " * (16384 - len(payload))
    assert len(exact) == 16384
    assert req(app.test_client(), "POST", "/chat", raw=exact).status_code == 200
    over = exact + b" "
    assert len(over) == 16385
    assert req(app.test_client(), "POST", "/chat", raw=over).status_code == 413
    assert db_counts(engine)["bookings"] == db_counts(engine)["reservations"] == 0


def test_T07_04_chat_rate_limit_boundary(lab):
    app, engine, users = lab
    client = app.test_client()
    results = [req(client, "POST", "/chat", {"question": "Hvornår har I åbent?"}).status_code for _ in range(21)]
    assert results == [200] * 20 + [429]
    assert db_counts(engine)["bookings"] == db_counts(engine)["reservations"] == 0


def test_T07_04_login_rate_limit_boundary(lab):
    app, engine, users = lab
    client = app.test_client()
    csrf = req(client, "GET", "/auth/csrf").json["csrf"]
    results = [req(client, "POST", "/auth/login", {"username": "unknown", "password": "synthetic-invalid"}, csrf).status_code for _ in range(7)]
    assert results == [401] * 6 + [429]


def test_T07_04_proposal_rate_limit_boundary(lab):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    slots = req(customer, "GET", f"/customer/slots?service=service&date={workday()}").json["slots"]
    start = slots[-1]["start"]
    results = [req(customer, "POST", "/customer/proposals", {"vehicle": "bil-a", "service": "service", "start": start}, token).status_code for _ in range(13)]
    assert results == [201] * 12 + [429]
    assert db_counts(engine)["bookings"] == db_counts(engine)["reservations"] == 0


def test_T07_04_accept_rate_limit_boundary(lab):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    draft = make_proposal(customer, token)
    results = [accept(customer, token, draft).status_code for _ in range(13)]
    assert results == [200] * 12 + [429]
    assert db_counts(engine)["bookings"] == db_counts(engine)["reservations"] == 1


def test_T07_04_customer_future_booking_limit(lab):
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    selected = []
    for offset in range(1, 8):
        day = now().astimezone(TZ).date() + timedelta(days=offset)
        if day.weekday() > 4:
            continue
        date_text = day.isoformat()
        slots = req(customer, "GET", f"/customer/slots?service=service&date={date_text}").json["slots"]
        selected.extend(slot["start"] for slot in slots if datetime.fromisoformat(slot["start"]).astimezone(TZ).minute == 0
                        and datetime.fromisoformat(slot["start"]).astimezone(TZ).hour in (8, 10, 12, 14))
        if len(selected) >= 6:
            break
    assert len(selected) >= 6
    statuses = []
    for start in selected[:6]:
        draft = make_proposal(customer, token, start=start)
        statuses.append(accept(customer, token, draft).status_code)
    assert statuses[:5] == [200] * 5 and statuses[5] == 409
    assert db_counts(engine)["bookings"] == db_counts(engine)["reservations"] == 5


def test_T07_02_03_slow_model_fallback_and_next_customer(lab, monkeypatch):
    import json
    from pathlib import Path
    from threading import Event
    from time import monotonic, sleep
    from backend.app.workshop.dialogue import TopicChoice
    from backend.app.workshop.lmstudio import LMStudioTopics
    app, engine, users = lab
    live = create_app({"APP_ENV": "testing", "DATABASE_URL": settings("test", "runtime")["APP_DATABASE_URL"], "LLM_MODE": "lmstudio"})
    first_started = Event()
    def controlled(adapter, question, deadline):
        if question == "slow synthetic request":
            first_started.set()
            sleep(4.2)
            return TopicChoice(topic="service")
        return TopicChoice(topic="aabent")
    monkeypatch.setattr(LMStudioTopics, "select", controlled)
    def post(question):
        return live.test_client().post("/api/v1/chat", base_url=BASE, headers={"Origin": ORIGIN}, json={"question": question})
    started = monotonic()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(post, "slow synthetic request")
        assert first_started.wait(1)
        second_started = monotonic()
        second = post("Hvornår har I åbent?")
        second_seconds = monotonic() - second_started
        first_result = first.result(timeout=5)
    result = {"test": "fault-injected slow model / concurrent request", "first_status": first_result.status_code,
              "first_fallback": first_result.json.get("message"), "first_total_seconds": round(monotonic() - started, 3),
              "second_status": second.status_code, "second_topic": second.json.get("fact", {}).get("topic"),
              "second_fallback": second.json.get("message"),
              "second_seconds": round(second_seconds, 3)}
    Path("test/evidence/07/slow-model-concurrency.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    assert first_result.status_code == 200 and "message" in first_result.json
    assert second.status_code == 200 and "message" in second.json and second_seconds < 1
    with live.app_context():
        live.extensions["sqlalchemy"].engine.dispose()


def test_T08_04_rejection_alert_on_fifth_foreign_access(lab, caplog):
    import logging
    app, engine, users = lab
    owner, to = sign_in(app, users, "kunde-a")
    intruder, ti = sign_in(app, users, "kunde-b")
    foreman, tf = sign_in(app, users, "vaerkfoerer")
    booked = accept(owner, to, make_proposal(owner, to))
    ref = booked.json["reference"]
    assert req(foreman, "POST", f"/foreman/bookings/{ref}/work-order", {}, tf).status_code == 200
    with caplog.at_level(logging.WARNING, logger="backend.app"):
        attempts = [req(intruder, "POST", f"/customer/bookings/{ref}/cancel", {}, ti).status_code for _ in range(4)]
        assert not any("Fem relevante afvisninger" in record.getMessage() for record in caplog.records)
        attempts.append(req(intruder, "POST", f"/customer/bookings/{ref}/cancel", {}, ti).status_code)
    assert attempts == [404] * 5
    warnings = [record.getMessage() for record in caplog.records if "Fem relevante afvisninger" in record.getMessage()]
    assert len(warnings) == 1
    with engine.connect() as conn:
        assert run(conn, "SELECT status='confirmed' FROM booking WHERE id=:ref", ref=ref).scalar_one()
        assert run(conn, "SELECT active FROM reservation WHERE booking_id=:ref", ref=ref).scalar_one()
        assert run(conn, "SELECT cancelled_at IS NULL FROM work_order WHERE booking_id=:ref", ref=ref).scalar_one()
        assert run(conn, "SELECT count(*) FROM event WHERE actor='account:kunde-b' AND kind='rejection'").scalar_one() == 5


def test_T08_04_application_role_cannot_change_events_and_release_marker_is_synthetic(lab):
    from sqlalchemy.exc import DBAPIError
    from backend.app.workshop.database import RELEASE, engine_for
    app, migration_engine, users = lab
    runtime_url = settings("test", "runtime")["APP_DATABASE_URL"]
    app_engine = engine_for(runtime_url, "llmp3_app")
    with app_engine.begin() as conn:
        run(conn, "INSERT INTO event(actor,occurred_at,version,kind,outcome) VALUES ('synthetic-test',:at,:version,'rejection','denied')", at=now(), version=RELEASE)
    for sql in ("UPDATE event SET outcome='ok' WHERE actor='synthetic-test'", "DELETE FROM event WHERE actor='synthetic-test'"):
        with pytest.raises(DBAPIError):
            with app_engine.begin() as conn:
                run(conn, sql)
    with migration_engine.begin() as conn:
        run(conn, "INSERT INTO release_record(approver,previous_version,next_version,outcome) VALUES ('synthetic-test-only',:old,:new,'approved')", old=RELEASE, new=RELEASE + "-test-only")
        assert run(conn, "SELECT count(*) FROM release_record WHERE approver='synthetic-test-only' AND next_version=:new", new=RELEASE + "-test-only").scalar_one() == 1
    with migration_engine.connect() as conn:
        assert run(conn, "SELECT count(*) FROM event WHERE actor='synthetic-test'").scalar_one() == 1
    app_engine.dispose()


def test_T08_05_retention_boundaries_sessions_proposals_and_active_booking(lab):
    import json
    from pathlib import Path
    from backend.app.workshop.identity import expire_sessions
    from backend.workshop_admin import retention
    app, engine, users = lab
    customer, token = sign_in(app, users, "kunde-a")
    created = now()
    first = accept(customer, token, make_proposal(customer, token))
    assert first.status_code == 200
    foreman, tf = sign_in(app, users, "vaerkfoerer")
    assert req(foreman, "POST", f"/foreman/bookings/{first.json['reference']}/work-order", {}, tf).status_code == 200
    assert req(customer, "POST", f"/customer/bookings/{first.json['reference']}/cancel", {}, token).status_code == 200
    unaccepted = make_proposal(customer, token)
    session_id = "synthetic-session-retention-boundary"
    with engine.begin() as conn:
        run(conn, "INSERT INTO web_session(session_id,data,expiry) VALUES (:id,:data,:expiry)",
            id=session_id, data=b"synthetic", expiry=(created + timedelta(minutes=30)).replace(tzinfo=None))
    future_day = now().astimezone(TZ).date() + timedelta(days=10)
    while future_day.weekday() > 4:
        future_day += timedelta(days=1)
    future_slots = req(customer, "GET", f"/customer/slots?service=service&date={future_day.isoformat()}").json["slots"]
    active = accept(customer, token, make_proposal(customer, token, start=future_slots[-1]["start"]))
    assert active.status_code == 200
    cleanup_engine = engine_for(settings("test", "cleanup")["LLMP3_CLEANUP_URL"], "llmp3_cleanup")
    with engine.connect() as conn:
        proposal_expiry = run(conn, "SELECT expires_at FROM proposal WHERE id=:id", id=unaccepted["id"]).scalar_one()
        session_expiry = run(conn, "SELECT expiry FROM web_session WHERE session_id=:id", id=session_id).scalar_one()
        booking_deadline = run(conn, "SELECT cancelled_at FROM booking WHERE id=:id", id=first.json["reference"]).scalar_one() + timedelta(days=7)
        event_deadline = run(conn, "SELECT max(occurred_at) FROM event WHERE booking_ref=:id", id=first.json["reference"]).scalar_one() + timedelta(days=30)
    with cleanup_engine.begin() as conn:
        retention(conn, proposal_expiry - timedelta(microseconds=1), expire_sessions)
    with engine.connect() as conn:
        proposal_before = run(conn, "SELECT count(*) FROM proposal WHERE id=:id", id=unaccepted["id"]).scalar_one()
    with cleanup_engine.begin() as conn:
        retention(conn, proposal_expiry, expire_sessions)
    with engine.connect() as conn:
        proposal_at = run(conn, "SELECT count(*) FROM proposal WHERE id=:id", id=unaccepted["id"]).scalar_one()
        session_before = run(conn, "SELECT count(*) FROM web_session WHERE session_id=:id", id=session_id).scalar_one()
    with cleanup_engine.begin() as conn:
        retention(conn, session_expiry - timedelta(microseconds=1), expire_sessions)
    with engine.connect() as conn:
        session_pre_boundary = run(conn, "SELECT count(*) FROM web_session WHERE session_id=:id", id=session_id).scalar_one()
    with cleanup_engine.begin() as conn:
        retention(conn, session_expiry, expire_sessions)
    with engine.connect() as conn:
        session_at = run(conn, "SELECT count(*) FROM web_session WHERE session_id=:id", id=session_id).scalar_one()
    with cleanup_engine.begin() as conn:
        retention(conn, booking_deadline - timedelta(microseconds=1), expire_sessions)
    with engine.connect() as conn:
        cancelled_before = run(conn, "SELECT count(*) FROM booking WHERE id=:id", id=first.json["reference"]).scalar_one()
        active_before = run(conn, "SELECT count(*) FROM booking WHERE id=:id", id=active.json["reference"]).scalar_one()
    with cleanup_engine.begin() as conn:
        retention(conn, booking_deadline, expire_sessions)
    with engine.connect() as conn:
        cancelled_at = run(conn, "SELECT count(*) FROM booking WHERE id=:id", id=first.json["reference"]).scalar_one()
        reservation_at = run(conn, "SELECT count(*) FROM reservation WHERE booking_id=:id", id=first.json["reference"]).scalar_one()
        order_at = run(conn, "SELECT count(*) FROM work_order WHERE booking_id=:id", id=first.json["reference"]).scalar_one()
        active_at_7d = run(conn, "SELECT count(*) FROM booking WHERE id=:id", id=active.json["reference"]).scalar_one()
    with cleanup_engine.begin() as conn:
        retention(conn, event_deadline - timedelta(microseconds=1), expire_sessions)
    with engine.connect() as conn:
        events_before = run(conn, "SELECT count(*) FROM event WHERE booking_ref=:id", id=first.json["reference"]).scalar_one()
    with cleanup_engine.begin() as conn:
        retention(conn, event_deadline, expire_sessions)
    with engine.connect() as conn:
        events_at = run(conn, "SELECT count(*) FROM event WHERE booking_ref=:id", id=first.json["reference"]).scalar_one()
    result = {"proposal": {"before_expiry": proposal_before, "at_expiry": proposal_at},
              "session_expiry_seconds": (session_expiry - created.replace(tzinfo=None)).total_seconds(),
              "session": {"before_30m": session_pre_boundary, "at_30m": session_at},
              "booking_7d": {"before": cancelled_before, "active_booking_preserved": active_before,
                             "at": cancelled_at, "reservation_at": reservation_at, "work_order_at": order_at,
                             "future_active_booking_at": active_at_7d},
              "events_30d": {"before": events_before, "at": events_at}}
    Path("test/evidence/08/retention-boundaries.json").write_text(json.dumps(result, indent=2) + "\n")
    cleanup_engine.dispose()
    assert proposal_before == 1 and proposal_at == 0
    assert session_pre_boundary == 1 and session_at == 0
    assert cancelled_before == 1 and cancelled_at == 0 and reservation_at == order_at == 0
    assert active_before == active_at_7d == 1
    assert events_before > 0 and events_at == 0
