import os
from contextlib import contextmanager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event, text

db = SQLAlchemy()
migrate = Migrate()

_db_meta = {}


def init_db(app, database_uri: str, db_meta: dict | None = None):
    """Initialize Flask-SQLAlchemy and Flask-Migrate for the Flask application."""
    global _db_meta
    _db_meta = db_meta or {}
    app.extensions["db_meta"] = dict(_db_meta)

    app.config["SQLALCHEMY_DATABASE_URI"] = database_uri
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    engine_options = {"pool_pre_ping": True}
    if not database_uri.startswith("sqlite"):
        engine_options["pool_recycle"] = 1800
        if _db_meta.get("ssl_required") or os.getenv("MYSQL_SSL", "").strip().lower() == "true":
            import certifi

            engine_options["connect_args"] = {"ssl": {"ca": certifi.where()}}
    else:
        engine_options["connect_args"] = {"check_same_thread": False}
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = engine_options

    db.init_app(app)
    migrate.init_app(app, db)

    with app.app_context():
        if database_uri.startswith("sqlite"):
            @event.listens_for(db.engine, "connect")
            def _enable_sqlite_fk(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON;")
                cursor.close()

        from . import models  # noqa: F401
        flask_env = os.getenv("FLASK_ENV", "development").strip().lower()
        skip_ddl = os.getenv("CIVICLEDGER_SKIP_CREATE_ALL") == "1"
        if not skip_ddl:
            if not database_uri.startswith("sqlite"):
                # Verify real MySQL/MariaDB connectivity loudly instead of masking errors
                with db.engine.connect() as conn:
                    ver = conn.execute(text("SELECT VERSION()")).scalar()
                _db_meta["server_version"] = ver
                app.extensions["db_meta"] = dict(_db_meta)
            if flask_env != "production" and database_uri.startswith("sqlite"):
                db.create_all()
        return db.engine


def get_db_meta() -> dict:
    return dict(_db_meta)


def get_engine():
    return db.engine


@contextmanager
def session_scope():
    try:
        yield db.session
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
