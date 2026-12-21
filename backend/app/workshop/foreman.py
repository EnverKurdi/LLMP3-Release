from ..errors import APIError
from .booking import BOOKING_SELECT, identifier, receipt
from .database import now, one, record, rows, run

SCOPE = """
    WHERE EXISTS (SELECT 1 FROM foreman_scope scope WHERE scope.account_id=:actor
                  AND scope.workshop_id=p.workshop_id)
"""


def overview(conn, actor):
    at = now()
    result = rows(conn, BOOKING_SELECT + SCOPE + """
        AND (p.ends_at > :at OR b.cancelled_at > :at - interval '7 days')
        ORDER BY p.starts_at LIMIT 50
    """, actor=actor, at=at)
    return [receipt(row, at, foreman=True) for row in result]


def create_order(conn, actor, ref):
    row = one(conn, BOOKING_SELECT + SCOPE + " AND b.id=:id FOR UPDATE OF b", actor=actor, id=ref)
    if not row:
        raise APIError(404)
    at = now()
    if row.status != "confirmed" or row.ends_at <= at:
        raise APIError(409)
    existing = one(conn, "SELECT id FROM work_order WHERE booking_id=:id", id=ref)
    if existing:
        return {"reference": ref, "work_order": existing.id}
    order = identifier()
    run(conn, "INSERT INTO work_order VALUES (:id,:ref,:actor,:at,NULL)", id=order, ref=ref, actor=actor, at=at)
    record(conn, f"account:{actor}", "work_order", at, ref)
    return {"reference": ref, "work_order": order}
