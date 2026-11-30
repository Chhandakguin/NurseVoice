"""
Clinical PDF Report Routes.

Provides:
- GET /api/visits/{id}/pdf: Stream official clinical documentation PDF for a finalized visit.
"""

import logging
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.visit import Visit
from app.models.clinical_record import ClinicalRecord
from app.models.care_task import CareTask
from app.services.pdf_generator import generate_clinical_record_pdf

logger = logging.getLogger("nursevoice.reports")
router = APIRouter(prefix="/api/visits", tags=["Reports & Exports"])


@router.get("/{visit_id}/pdf")
def export_visit_clinical_pdf(visit_id: int, db: Session = Depends(get_db)):
    """
    Generates and streams a professional ReportLab A4 clinical summary PDF.
    Strictly blocked (HTTP 400) if the record is not finalized.
    """
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Visit #{visit_id} not found.")

    if visit.status != "finalized":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot export unfinalized visit #{visit_id}. Only finalized clinical documentation can be exported to PDF."
        )

    record = visit.clinical_record
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clinical record for Visit #{visit_id} not found."
        )

    care_tasks = db.query(CareTask).filter(CareTask.visit_id == visit_id).all()

    try:
        pdf_bytes = generate_clinical_record_pdf(visit=visit, record=record, care_tasks=care_tasks)
        filename = f"nursevoice_visit_{visit_id}_{visit.visit_date.strftime('%Y%m%d')}.pdf"
        
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
                "Cache-Control": "no-cache, no-store, must-revalidate"
            }
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as e:
        logger.error(f"Failed to generate clinical PDF for visit #{visit_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to generate clinical summary PDF.")
