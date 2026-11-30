import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

# Ensure sqlite instance folder exists
if settings.DATABASE_URL.startswith("sqlite:///"):
    db_file_path = settings.DATABASE_URL.replace("sqlite:///", "")
    dir_name = os.path.dirname(db_file_path)
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}
)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    if settings.DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(bind=None):
    """Apply additive SQLite migrations; historical staff attribution stays NULL."""
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import SQLAlchemyError
    import app.models  # register all tables

    target = bind if bind is not None else engine
    additions = {
        "clinical_records": {"verified_vitals": "JSON DEFAULT '{}'",
                             "correction_evidence": "JSON DEFAULT '{}'",
                             "not_measured_fields": "JSON DEFAULT '{}'"},
        "care_tasks": {"is_verified": "BOOLEAN DEFAULT 0",
                       "provenance": "VARCHAR(50) DEFAULT 'extracted'",
                       "evidence": "JSON DEFAULT '{}'"},
        "visits": {"staff_user_id": "INTEGER REFERENCES users(id)"},
        "audit_logs": {"actor_user_id": "INTEGER REFERENCES users(id)"},
    }
    try:
        with target.begin() as conn:
            if target.dialect.name == "sqlite":
                conn.exec_driver_sql("BEGIN IMMEDIATE")
            Base.metadata.create_all(bind=conn)
            for table, fields in additions.items():
                columns = {col["name"] for col in inspect(conn).get_columns(table)}
                for name, definition in fields.items():
                    if name not in columns:
                        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
    except SQLAlchemyError as exc:
        raise RuntimeError("NurseVoice database migration failed. Check schema and database permissions.") from exc


def lock_visit(db, visit_id):
    """Reserve the SQLite write transaction before evaluating mutable visit state."""
    from sqlalchemy import text

    db.execute(text("UPDATE visits SET id = id WHERE id = :id"), {"id": visit_id})
    db.expire_all()
