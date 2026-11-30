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
from scripts.provision_accounts import provision_demo
from app.security import clinical_scope
from app.routes import auth, portal


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifespan handler."""
    # 1. Initialize SQLite tables
    print("[LIFESPAN] Initializing database schema...")
    init_db()

    if settings.DEMO_MODE:
        from app.database import SessionLocal
        with SessionLocal() as db:
            provision_demo(db)

    yield
    print("[LIFESPAN] Application shutdown complete.")


app = FastAPI(
    title="NurseVoice API",
    description="Voice-First Nursing Documentation Assistant for Indian Home Healthcare",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None, redoc_url=None, openapi_url=None
)

# Mount static files
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Mount Routers
app.include_router(auth.router)
app.include_router(portal.router)
app.include_router(pages_router)
app.include_router(patients_router, dependencies=[Depends(clinical_scope)])
app.include_router(visits_router, dependencies=[Depends(clinical_scope)])
app.include_router(transcripts_router, dependencies=[Depends(clinical_scope)])
app.include_router(wispr_router, dependencies=[Depends(clinical_scope)])
app.include_router(extraction_router, dependencies=[Depends(clinical_scope)])
app.include_router(verification_router, dependencies=[Depends(clinical_scope)])
app.include_router(handovers_router, dependencies=[Depends(clinical_scope)])
app.include_router(reports_router, dependencies=[Depends(clinical_scope)])
app.include_router(care_tasks_router, dependencies=[Depends(clinical_scope)])


@app.get("/health", tags=["System"])
def healthcheck(db: Session = Depends(get_db)):
    """Healthcheck endpoint verifying ASGI server and SQLite database connection."""
    try:
        # Run simple SELECT 1
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "healthy", "database": "connected"}


@app.middleware("http")
async def private_responses(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return response


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.PORT, reload=True)
