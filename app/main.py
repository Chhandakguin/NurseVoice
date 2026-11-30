import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.config import settings
from app.database import init_db, get_db
from app.routes import (
    pages_router,
    patients_router,
    visits_router,
    transcripts_router,
    wispr_router,
    extraction_router,
    verification_router,
    handovers_router,
    reports_router,
    care_tasks_router
)
from scripts.seed_database import seed_patients


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifespan handler."""
    # 1. Initialize SQLite tables
    print("[LIFESPAN] Initializing database schema...")
    init_db()

    # 2. Auto-seed synthetic patients if table is empty
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        count = seed_patients(db=db)
        print(f"[LIFESPAN] Database ready. Synthetic patients seeded/verified ({count} newly inserted).")
    except Exception as e:
        print(f"[LIFESPAN ERROR] Seeding encountered: {e}")
    finally:
        db.close()

    yield
    print("[LIFESPAN] Application shutdown complete.")


app = FastAPI(
    title="NurseVoice API",
    description="Voice-First Nursing Documentation Assistant for Indian Home Healthcare",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Mount static files
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Mount Routers
app.include_router(pages_router)
app.include_router(patients_router)
app.include_router(visits_router)
app.include_router(transcripts_router)
app.include_router(wispr_router)
app.include_router(extraction_router)
app.include_router(verification_router)
app.include_router(handovers_router)
app.include_router(reports_router)
app.include_router(care_tasks_router)


@app.get("/health", tags=["System"])
def healthcheck(db: Session = Depends(get_db)):
    """Healthcheck endpoint verifying ASGI server and SQLite database connection."""
    try:
        # Run simple SELECT 1
        db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": "nursevoice",
        "version": "0.1.0",
        "environment": settings.ENV,
        "database": db_status
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.PORT, reload=True)
