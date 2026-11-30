from app.routes.pages import router as pages_router
from app.routes.patients import router as patients_router
from app.routes.visits import router as visits_router
from app.routes.transcripts import router as transcripts_router
from app.routes.wispr import router as wispr_router
from app.routes.extraction import router as extraction_router
from app.routes.verification import router as verification_router
from app.routes.handovers import router as handovers_router
from app.routes.reports import router as reports_router
from app.routes.care_tasks import router as care_tasks_router

__all__ = [
    "pages_router",
    "patients_router",
    "visits_router",
    "transcripts_router",
    "wispr_router",
    "extraction_router",
    "verification_router",
    "handovers_router",
    "reports_router",
    "care_tasks_router",
]
