from datetime import timedelta
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from ..errors import APIError
from .catalog import terms_for
from .database import now, one, record, rows, run
from .planning import COPENHAGEN, eligible_mechanics, slots


def identifier():
    return str(uuid4())


def proposal_view(row):
    return dict(
        id=row.id, version=row.version, title=row.title, price_ore=row.price_ore, terms=row.terms,
        vehicle=row.vehicle, workshop=row.workshop, start=row.starts_at.isoformat(),
        end=row.ends_at.isoformat(), expires=row.expires_at.isoformat(), catalog_version=row.catalog_version,
    )


def new_proposal(conn, owner, vehicle, service_id, start):
    at = now()
    service = terms_for(conn, service_id)
    car = one(conn, "SELECT label FROM vehicle WHERE id=:id AND customer_id=:owner", id=vehicle, owner=owner)
    if not car or not service:
        raise APIError(404)
    if start <= at or start.isoformat() not in {
        slot["start"] for slot in slots(conn, service, start.astimezone(COPENHAGEN).date(), at)
    }:
        raise APIError(409)
    row = one(conn, """
        INSERT INTO proposal(id,customer_id,vehicle_id,service_id,workshop_id,starts_at,ends_at,
            created_at,expires_at,version,catalog_version,title,price_ore,terms)
        VALUES (:id,:owner,:vehicle,:service,:site,:start,:end,:at,:expires,:version,:catalog,:title,:price,:terms)
        RETURNING *, CAST(:label AS text) AS vehicle, CAST(:workshop AS text) AS workshop
    """, id=identifier(), owner=owner, vehicle=vehicle, service=service.id, site=service.workshop_id,
        start=start, end=start + timedelta(minutes=service.duration), at=at,
        expires=min(start, at + timedelta(minutes=15)), version=identifier(), catalog=service.version,
        title=service.title, price=service.price_ore, terms=service.terms, label=car.label, workshop=service.workshop)
    return proposal_view(row)


BOOKING_SELECT = """
    SELECT b.id AS reference,b.status,b.cancelled_at,p.title,p.price_ore,p.terms,p.starts_at,p.ends_at,
           p.catalog_version,p.customer_id,v.label AS vehicle,w.name AS workshop,o.id AS work_order
    FROM booking b JOIN proposal p ON p.id=b.proposal_id
    JOIN vehicle v ON v.id=p.vehicle_id JOIN workshop w ON w.id=p.workshop_id
    LEFT JOIN work_order o ON o.booking_id=b.id
"""


def receipt(row, at, foreman=False):
    status = row.status if row.status == "cancelled" or row.ends_at > at else "completed"
    data = dict(
        reference=row.reference, status=status, title=row.title, price_ore=row.price_ore, terms=row.terms,
        start=row.starts_at.isoformat(), end=row.ends_at.isoformat(), catalog_version=row.catalog_version,
        vehicle=row.vehicle, workshop=row.workshop, can_cancel=row.status == "confirmed" and row.starts_at > at,
    )
    if foreman:
        data["work_order"] = row.work_order
        data["can_create_order"] = status == "confirmed" and row.work_order is None
    return data


def by_owner(conn, owner):
    at = now()
    result = rows(conn, BOOKING_SELECT + """
        WHERE p.customer_id=:owner ORDER BY p.starts_at DESC LIMIT 50
    """, owner=owner)
    return [receipt(row, at) for row in result]


def confirm(conn, owner, proposal_id, version):
    run(conn, "SELECT lock_booking_actor(:owner)", owner=owner)
    run(conn, "SELECT lock_booking_proposal(:id,:owner)", id=proposal_id, owner=owner)
    proposal = one(conn, "SELECT * FROM proposal WHERE id=:id AND customer_id=:owner", id=proposal_id, owner=owner)
    if not proposal:
        raise APIError(404)
    if proposal.version != version:
        raise APIError(409)
    existing = one(conn, BOOKING_SELECT + " WHERE b.proposal_id=:id", id=proposal_id)
    if existing:
        return receipt(existing, now())
    run(conn, "SELECT lock_workshop_mechanics(:site)", site=proposal.workshop_id)
    at = now()
    if proposal.expires_at <= at or proposal.starts_at <= at:
        raise APIError(409)
    terms = terms_for(conn, proposal.service_id)
    if not terms or (
        terms.workshop_id, terms.version, terms.title, terms.price_ore, terms.terms, timedelta(minutes=terms.duration)
    ) != (
        proposal.workshop_id, proposal.catalog_version, proposal.title, proposal.price_ore, proposal.terms,
        proposal.ends_at - proposal.starts_at,
    ):
        raise APIError(409)
    count = run(conn, """
        SELECT count(*) FROM booking b JOIN proposal p ON p.id=b.proposal_id
        WHERE p.customer_id=:owner AND b.status='confirmed' AND p.starts_at > :at
    """, owner=owner, at=at).scalar_one()
    if count >= 5:
        raise APIError(409)
    mechanics = eligible_mechanics(conn, proposal)
    for mechanic in mechanics:
        ref = identifier()
        try:
            with conn.begin_nested():
                run(conn, "INSERT INTO booking(id,proposal_id,created_at) VALUES (:id,:proposal,:at)",
                    id=ref, proposal=proposal_id, at=at)
                run(conn, """
                    INSERT INTO reservation(booking_id,mechanic_id,starts_at,ends_at)
                    VALUES (:id,:mechanic,:start,:end)
                """, id=ref, mechanic=mechanic.id, start=proposal.starts_at, end=proposal.ends_at)
                record(conn, f"account:{owner}", "booking", at, ref)
        except IntegrityError as error:
            if getattr(error.orig, "sqlstate", None) == "23P01":
                continue
            raise
        return receipt(one(conn, BOOKING_SELECT + " WHERE b.id=:id", id=ref), at)
    raise APIError(409)


def cancel(conn, owner, ref):
    run(conn, "SELECT lock_booking_actor(:owner)", owner=owner)
    row = one(conn, BOOKING_SELECT + " WHERE b.id=:id AND p.customer_id=:owner FOR UPDATE OF b", id=ref, owner=owner)
    if not row:
        raise APIError(404)
    at = now()
    if row.status == "cancelled":
        return receipt(row, at)
    if row.starts_at <= at:
        raise APIError(409)
    run(conn, "UPDATE booking SET status='cancelled',cancelled_at=:at WHERE id=:id", id=ref, at=at)
    run(conn, "UPDATE reservation SET active=false WHERE booking_id=:id", id=ref)
    run(conn, "UPDATE work_order SET cancelled_at=:at WHERE booking_id=:id", id=ref, at=at)
    record(conn, f"account:{owner}", "cancellation", at, ref)
    return receipt(one(conn, BOOKING_SELECT + " WHERE b.id=:id", id=ref), at)
