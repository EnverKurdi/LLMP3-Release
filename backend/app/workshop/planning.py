from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from ..errors import APIError
from .database import rows

COPENHAGEN = ZoneInfo("Europe/Copenhagen")
STEP = timedelta(minutes=15)
WINDOW = 14

ELIGIBLE = """
    m.workshop_id=:site AND NOT EXISTS (
        SELECT 1 FROM service_skill required
        WHERE required.service_id=:service AND NOT EXISTS (
            SELECT 1 FROM mechanic_skill held
            WHERE held.mechanic_id=m.id AND held.skill_id=required.skill_id
        )
    )
"""


def calendar_window(day, at):
    local_date = at.astimezone(COPENHAGEN).date()
    if not local_date <= day <= local_date + timedelta(days=WINDOW):
        raise APIError(422)
    return (
        datetime.combine(day, time.min, COPENHAGEN),
        datetime.combine(day + timedelta(days=1), time.min, COPENHAGEN),
    )


def slots(connection, service, day, at):
    start, end = calendar_window(day, at)
    # Generate candidates within the requested day and test full coverage for each candidate.
    result = rows(connection, """
        WITH candidates AS (
            SELECT generate_series(CAST(:start AS timestamptz), CAST(:end AS timestamptz)
                - interval '15 minutes', interval '15 minutes') AS starts_at
        ), intervals AS (
            SELECT starts_at, starts_at + make_interval(mins => :minutes) AS ends_at
            FROM candidates WHERE starts_at > :at
        )
        SELECT starts_at,ends_at FROM intervals i
        WHERE ends_at <= :end AND EXISTS (
            SELECT 1 FROM mechanic m WHERE """ + ELIGIBLE + """
            AND EXISTS (SELECT 1 FROM shift sh WHERE sh.mechanic_id=m.id
                AND sh.starts_at <= i.starts_at AND sh.ends_at >= i.ends_at)
            AND NOT EXISTS (SELECT 1 FROM reservation r WHERE r.mechanic_id=m.id AND r.active
                AND tstzrange(r.starts_at,r.ends_at,'[)') && tstzrange(i.starts_at,i.ends_at,'[)'))
        ) ORDER BY starts_at
    """, start=start, end=end, minutes=service.duration, at=at, site=service.workshop_id, service=service.id)
    return [{"start": row.starts_at.isoformat(), "end": row.ends_at.isoformat()} for row in result]


def eligible_mechanics(connection, proposal):
    return rows(connection, """
        SELECT m.id FROM mechanic m WHERE """ + ELIGIBLE + """
        AND EXISTS (SELECT 1 FROM shift sh WHERE sh.mechanic_id=m.id
            AND sh.starts_at <= :start AND sh.ends_at >= :end)
        AND NOT EXISTS (SELECT 1 FROM reservation r WHERE r.mechanic_id=m.id AND r.active
            AND tstzrange(r.starts_at,r.ends_at,'[)') && tstzrange(:start,:end,'[)'))
        ORDER BY m.id
    """, site=proposal.workshop_id, service=proposal.service_id, start=proposal.starts_at, end=proposal.ends_at)
