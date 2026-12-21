from .database import one, rows


def fact_card(connection, topic):
    row = one(connection, """
        SELECT topic,title,detail,source,version FROM fact WHERE topic=:topic AND published
    """, topic=topic)
    return dict(row) if row else None


def services(connection):
    return [dict(row) for row in rows(connection, """
        SELECT s.id,s.topic,f.title,f.detail,f.source,f.version,s.duration,s.price_ore,s.terms,w.name AS workshop
        FROM service s JOIN fact f ON (f.topic,f.version)=(s.topic,s.version)
        JOIN workshop w ON w.id=s.workshop_id WHERE f.published ORDER BY w.name,f.title
    """)]


def terms_for(connection, service):
    return one(connection, """
        SELECT s.id,s.workshop_id,s.duration,s.price_ore,s.terms,f.title,f.version,w.name AS workshop
        FROM service s JOIN fact f ON (f.topic,f.version)=(s.topic,s.version)
        JOIN workshop w ON w.id=s.workshop_id WHERE s.id=:id AND f.published
    """, id=service)
