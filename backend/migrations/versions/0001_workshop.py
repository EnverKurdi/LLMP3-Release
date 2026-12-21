"""Initial PostgreSQL schema, interval invariant, and role grants."""
from alembic import op

revision = "0001_workshop"
down_revision = None

DDL = """
CREATE EXTENSION btree_gist;
CREATE TABLE workshop (id text PRIMARY KEY, name text NOT NULL);
CREATE TABLE account (
    id text PRIMARY KEY, username text UNIQUE NOT NULL, password_hash text NOT NULL,
    role text NOT NULL CHECK (role IN ('customer','foreman')), active boolean NOT NULL DEFAULT true,
    auth_version integer NOT NULL DEFAULT 1 CHECK (auth_version > 0)
);
CREATE TABLE customer (id text PRIMARY KEY REFERENCES account(id));
CREATE TABLE vehicle (
    id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customer(id), label text NOT NULL,
    UNIQUE (id, customer_id)
);
CREATE TABLE foreman_scope (
    account_id text REFERENCES account(id), workshop_id text REFERENCES workshop(id),
    PRIMARY KEY (account_id, workshop_id)
);
CREATE TABLE mechanic (
    id text PRIMARY KEY, workshop_id text NOT NULL REFERENCES workshop(id),
    UNIQUE (id, workshop_id)
);
CREATE TABLE skill (id text PRIMARY KEY);
CREATE TABLE mechanic_skill (
    mechanic_id text REFERENCES mechanic(id), skill_id text REFERENCES skill(id),
    PRIMARY KEY (mechanic_id, skill_id)
);
CREATE TABLE shift (
    mechanic_id text REFERENCES mechanic(id), starts_at timestamptz NOT NULL,
    ends_at timestamptz NOT NULL CHECK (ends_at > starts_at),
    PRIMARY KEY (mechanic_id, starts_at)
);
CREATE TABLE fact (
    topic text NOT NULL, version integer NOT NULL CHECK (version > 0), title text NOT NULL,
    detail text NOT NULL, source text NOT NULL, published boolean NOT NULL,
    PRIMARY KEY (topic, version)
);
CREATE UNIQUE INDEX one_published_fact ON fact (topic) WHERE published;
CREATE TABLE service (
    id text PRIMARY KEY, workshop_id text NOT NULL REFERENCES workshop(id), topic text NOT NULL,
    version integer NOT NULL, duration integer NOT NULL CHECK (duration BETWEEN 15 AND 480),
    price_ore integer NOT NULL CHECK (price_ore >= 0), terms text NOT NULL,
    FOREIGN KEY (topic, version) REFERENCES fact(topic, version),
    UNIQUE (id, workshop_id)
);
CREATE TABLE service_skill (
    service_id text REFERENCES service(id), skill_id text REFERENCES skill(id),
    PRIMARY KEY (service_id, skill_id)
);
CREATE TABLE proposal (
    id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customer(id), vehicle_id text NOT NULL,
    service_id text NOT NULL, workshop_id text NOT NULL, starts_at timestamptz NOT NULL,
    ends_at timestamptz NOT NULL CHECK (ends_at > starts_at), created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL CHECK (
        expires_at > created_at AND expires_at <= starts_at AND expires_at <= created_at + interval '15 minutes'
    ),
    version text UNIQUE NOT NULL, catalog_version integer NOT NULL CHECK (catalog_version > 0),
    title text NOT NULL, price_ore integer NOT NULL CHECK (price_ore >= 0), terms text NOT NULL,
    FOREIGN KEY (vehicle_id, customer_id) REFERENCES vehicle(id, customer_id),
    FOREIGN KEY (service_id, workshop_id) REFERENCES service(id, workshop_id)
);
CREATE TABLE booking (
    id text PRIMARY KEY, proposal_id text UNIQUE NOT NULL REFERENCES proposal(id),
    status text NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed','cancelled')),
    created_at timestamptz NOT NULL, cancelled_at timestamptz,
    CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
);
CREATE TABLE reservation (
    booking_id text PRIMARY KEY REFERENCES booking(id) ON DELETE CASCADE,
    mechanic_id text NOT NULL REFERENCES mechanic(id),
    starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL CHECK (ends_at > starts_at),
    active boolean NOT NULL DEFAULT true,
    CONSTRAINT reservation_no_overlap EXCLUDE USING gist
        (mechanic_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (active)
);
CREATE TABLE work_order (
    id text PRIMARY KEY, booking_id text UNIQUE NOT NULL REFERENCES booking(id) ON DELETE CASCADE,
    actor_id text NOT NULL REFERENCES account(id), created_at timestamptz NOT NULL, cancelled_at timestamptz
);
CREATE TABLE event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor text NOT NULL, booking_ref text, occurred_at timestamptz NOT NULL,
    version text NOT NULL, kind text NOT NULL CHECK (kind IN
        ('booking','cancellation','work_order','rejection','rejection_signal')),
    outcome text NOT NULL CHECK (outcome IN ('ok','denied','signal'))
);
CREATE INDEX event_retention ON event (occurred_at);
CREATE TABLE release_record (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    approver text NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now(),
    previous_version text NOT NULL, next_version text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('approved','rejected'))
);
CREATE TABLE web_session (
    id serial PRIMARY KEY, session_id varchar(255) UNIQUE, data bytea, expiry timestamp
);
CREATE INDEX web_session_expiry ON web_session (expiry);
CREATE INDEX proposal_expiry ON proposal (expires_at);
CREATE INDEX past_bookings ON proposal (ends_at);
CREATE INDEX customer_proposals ON proposal (customer_id);
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO llmp3_app, llmp3_cleanup;
GRANT SELECT ON workshop, account, customer, vehicle, foreman_scope, mechanic, skill,
    mechanic_skill, shift, fact, service, service_skill, proposal, booking, reservation, work_order, web_session TO llmp3_app;
GRANT INSERT ON proposal, booking, reservation, work_order, event, web_session TO llmp3_app;
GRANT UPDATE (status,cancelled_at) ON booking TO llmp3_app;
GRANT UPDATE (cancelled_at) ON work_order TO llmp3_app;
GRANT UPDATE (active) ON reservation TO llmp3_app;
GRANT UPDATE, DELETE ON web_session TO llmp3_app;
GRANT USAGE ON SEQUENCE web_session_id_seq TO llmp3_app;
GRANT SELECT, DELETE ON proposal, booking, event, web_session TO llmp3_cleanup;
CREATE FUNCTION lock_booking_actor(actor_id text) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public
AS 'SELECT 1 FROM public.customer WHERE id = actor_id FOR UPDATE';
REVOKE ALL ON FUNCTION lock_booking_actor(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lock_booking_actor(text) TO llmp3_app;
CREATE FUNCTION lock_workshop_mechanics(site text) RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public
AS 'SELECT 1 FROM public.mechanic WHERE workshop_id = site ORDER BY id FOR UPDATE';
REVOKE ALL ON FUNCTION lock_workshop_mechanics(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lock_workshop_mechanics(text) TO llmp3_app;
"""


def upgrade():
    for statement in DDL.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    op.execute("DROP FUNCTION lock_workshop_mechanics(text), lock_booking_actor(text)")
    op.execute("""
        DROP TABLE web_session, release_record, event, work_order, reservation, booking, proposal,
        service_skill, service, fact, shift, mechanic_skill, skill, mechanic, foreman_scope,
        vehicle, customer, account, workshop
    """)
    op.execute("DROP EXTENSION btree_gist")
