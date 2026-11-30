"""
SBAR Clinical Handover Routes.

Provides:
- GET /api/visits/{id}/handover: Single visit SBAR handover.
- GET /api/patients/{id}/handover: Longitudinal multi-visit SBAR handover.
"""

import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.handover import SBARHandoverRead
from app.services.handover import generate_visit_sbar, generate_patient_longitudinal_sbar

logger = logging.getLogger("nursevoice.handovers")
router = APIRouter(prefix="/api", tags=["SBAR Handovers"])


@router.get("/visits/{visit_id}/handover", response_model=SBARHandoverRead)
def get_visit_sbar_handover(visit_id: int, db: Session = Depends(get_db)):
    """
    Returns an objective single-visit SBAR handover for a finalized visit.
    Blocks unfinalized visits with HTTP 400.
    """
    try:
        sbar = generate_visit_sbar(visit_id=visit_id, db=db)
        return sbar
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as e:
        logger.error(f"Error generating SBAR handover for visit #{visit_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to generate clinical handover.")


@router.get("/patients/{patient_id}/handover", response_model=SBARHandoverRead)
def get_patient_longitudinal_sbar_handover(patient_id: int, db: Session = Depends(get_db)):
    """
    Returns a longitudinal multi-visit SBAR handover across finalized patient visits.
    Requires at least one finalized visit.
    """
    try:
        sbar = generate_patient_longitudinal_sbar(patient_id=patient_id, db=db)
        return sbar
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as e:
        logger.error(f"Error generating longitudinal SBAR handover for patient #{patient_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to generate longitudinal handover.")
