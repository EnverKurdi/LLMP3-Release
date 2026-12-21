import os
from pathlib import Path

from alembic import context
from dotenv import dotenv_values
from sqlalchemy import create_engine

from backend.app.workshop.database import local_url

root = Path(__file__).resolve().parents[2]
settings = dotenv_values(root / ".local-db/migration.env", interpolate=False) | dict(os.environ)
engine = create_engine(local_url(settings.get("LLMP3_MIGRATION_URL"), "llmp3_migrate"), hide_parameters=True)
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
