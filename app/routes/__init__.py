from app.routes.pages import router as pages_router
from app.routes.patients import router as patients_router
from app.routes.visits import router as visits_router
from app.routes.transcripts import router as transcripts_router
from app.routes.wispr import router as wispr_router
from app.routes.extraction import router as extraction_router
from app.routes.verification import router as verification_router

__all__ = [
    "pages_router",
    "patients_router",
    "visits_router",
    "transcripts_router",
    "wispr_router",
    "extraction_router",
    "verification_router",
]
