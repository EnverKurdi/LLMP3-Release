"""Allow the app to lock an owned proposal without write access to its terms."""
from alembic import op

revision = "0002_proposal_lock"
down_revision = "0001_workshop"


def upgrade():
    op.execute("""
        CREATE FUNCTION lock_booking_proposal(proposal_id text, owner_id text) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public
        AS 'SELECT 1 FROM public.proposal WHERE id=proposal_id AND customer_id=owner_id FOR UPDATE'
    """)
    op.execute("REVOKE ALL ON FUNCTION lock_booking_proposal(text,text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION lock_booking_proposal(text,text) TO llmp3_app")


def downgrade():
    op.execute("DROP FUNCTION lock_booking_proposal(text,text)")
