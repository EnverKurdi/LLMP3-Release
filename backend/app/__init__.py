from flask import Flask

from .config import load_config
from .errors import register_error_handlers
from .extensions import init_extensions
from .health.routes import health_bp
from .security.access import register_access_control
from .security.headers import register_security_headers
from .security.validation import enforce_body_limit


def create_app(test_config=None):
    config = load_config(test_config)
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(config)
    app.url_map.merge_slashes = False

    init_extensions(app)
    register_error_handlers(app)
    register_security_headers(app)
    register_access_control(app)
    app.before_request(enforce_body_limit)

    app.register_blueprint(health_bp, url_prefix="/api/v1")
    if config["DATABASE_URL"]:
        from flask_sqlalchemy import SQLAlchemy

        from .workshop.database import engine_options, one
        from .workshop.identity import init_identity
        from .workshop.routes import register_workshop
        from .config import ConfigurationError
        from sqlalchemy.exc import SQLAlchemyError

        app.config.update(SQLALCHEMY_DATABASE_URI=config["DATABASE_URL"], SQLALCHEMY_ENGINE_OPTIONS=engine_options())
        db = SQLAlchemy(app)
        with app.app_context():
            engine = db.engine
            try:
                with engine.connect() as conn:
                    state = one(conn, """
                        SELECT to_regclass('public.web_session') IS NOT NULL AS ready,
                               to_regprocedure('public.lock_booking_proposal(text,text)') IS NOT NULL AS locks,
                               has_schema_privilege(current_user,'public','CREATE') AS ddl
                    """)
                if not state.ready or not state.locks or state.ddl:
                    raise ConfigurationError("Migrér databasen, og brug den begrænsede driftsrolle.")
            except SQLAlchemyError:
                raise ConfigurationError("Den private PostgreSQL-database kunne ikke nås.") from None
        init_identity(app, engine)
        register_workshop(app, engine)
    return app
