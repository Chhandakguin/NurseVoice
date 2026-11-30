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


def init_db():
    # Import all models to ensure registration before create_all
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)

    # Auto-migration for SQLite schema updates
    if settings.DATABASE_URL.startswith("sqlite"):
        from sqlalchemy import text
        with engine.connect() as conn:
            try:
                # clinical_records migrations
                res = conn.execute(text("PRAGMA table_info(clinical_records)"))
                cols = [row[1] for row in res.fetchall()]
                if cols and "verified_vitals" not in cols:
                    conn.execute(text("ALTER TABLE clinical_records ADD COLUMN verified_vitals JSON DEFAULT '{}'"))
                    conn.commit()
                if cols and "correction_evidence" not in cols:
                    conn.execute(text("ALTER TABLE clinical_records ADD COLUMN correction_evidence JSON DEFAULT '{}'"))
                    conn.commit()
                if cols and "not_measured_fields" not in cols:
                    conn.execute(text("ALTER TABLE clinical_records ADD COLUMN not_measured_fields JSON DEFAULT '{}'"))
                    conn.commit()

                # care_tasks migrations
                t_res = conn.execute(text("PRAGMA table_info(care_tasks)"))
                t_cols = [row[1] for row in t_res.fetchall()]
                if t_cols and "is_verified" not in t_cols:
                    conn.execute(text("ALTER TABLE care_tasks ADD COLUMN is_verified BOOLEAN DEFAULT 0"))
                    conn.commit()
                if t_cols and "provenance" not in t_cols:
                    conn.execute(text("ALTER TABLE care_tasks ADD COLUMN provenance VARCHAR(50) DEFAULT 'extracted'"))
                    conn.commit()
                if t_cols and "evidence" not in t_cols:
                    conn.execute(text("ALTER TABLE care_tasks ADD COLUMN evidence JSON DEFAULT '{}'"))
                    conn.commit()
            except Exception:
                pass

def lock_visit(db, visit_id):
    """Reserve the SQLite write transaction before evaluating mutable visit state."""
    from sqlalchemy import text

    db.execute(text("UPDATE visits SET id = id WHERE id = :id"), {"id": visit_id})
    db.expire_all()
