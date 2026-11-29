"""
Clinical Extraction API Endpoints.

Provides:
- POST /api/visits/{visit_id}/extract: Triggers extraction, updates record & care tasks.
- GET /api/visits/{visit_id}/clinical-record: Retrieves current clinical record and field evidence.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.visit import Visit
from app.models.clinical_record import ClinicalRecord
from app.schemas.clinical import ClinicalRecordRead
from app.services.extraction_manager import process_clinical_extraction

router = APIRouter(prefix="/api/visits", tags=["Clinical Extraction"])


@router.post("/{visit_id}/extract", response_model=ClinicalRecordRead, status_code=status.HTTP_200_OK)
def extract_visit_record(visit_id: int, db: Session = Depends(get_db)):
    """
    Triggers multilingual clinical entity extraction on the visit's saved transcript.
    - Prevents overwriting finalized records (HTTP 409).
    - Validates evidence against transcript excerpts.
    - Flags biological thresholds, missing fields, and ambiguous units.
    - Increments revision and resets verification status to 'unverified'.
    """
    record = process_clinical_extraction(visit_id=visit_id, db=db)
    return record


@router.get("/{visit_id}/clinical-record", response_model=ClinicalRecordRead)
def get_clinical_record(visit_id: int, db: Session = Depends(get_db)):
    """Retrieve extracted clinical record with field evidence and review flags."""
    record = db.query(ClinicalRecord).filter(ClinicalRecord.visit_id == visit_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clinical record for Visit {visit_id} not found."
        )
    return record
