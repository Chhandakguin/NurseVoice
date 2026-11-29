from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.visit import Visit
from app.models.patient import Patient
from app.models.audit_log import AuditLog
from app.schemas.visit import VisitCreate, VisitRead, VisitSummary

router = APIRouter(prefix="/api/visits", tags=["Visits"])


@router.get("", response_model=List[VisitSummary])
def list_visits(patient_id: int = None, db: Session = Depends(get_db)):
    """List visits, optionally filtered by patient_id."""
    query = db.query(Visit)
    if patient_id:
        query = query.filter(Visit.patient_id == patient_id)
    visits = query.order_by(Visit.visit_date.desc()).all()

    summaries = []
    for v in visits:
        summaries.append(VisitSummary(
            id=v.id,
            patient_id=v.patient_id,
            patient_name=v.patient.name if v.patient else None,
            patient_uid=v.patient.patient_uid if v.patient else None,
            visit_date=v.visit_date,
            nurse_name=v.nurse_name,
            mode=v.mode,
            status=v.status,
            consent_status=v.consent_status,
            external_meeting_id=v.external_meeting_id,
            has_transcript=v.transcript is not None,
            verification_status=v.clinical_record.verification_status if v.clinical_record else None
        ))
    return summaries


@router.post("", response_model=VisitRead, status_code=status.HTTP_201_CREATED)
def create_visit(payload: VisitCreate, db: Session = Depends(get_db)):
    """Start a new nursing documentation session with duplicate prevention and consent tracking."""
    # 1. Verify patient exists
    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Patient ID {payload.patient_id} not found")

    # 2. Check for duplicate Wispr meeting imports (Minor Correction 3)
    if payload.external_meeting_id:
        existing_meeting = db.query(Visit).filter(Visit.external_meeting_id == payload.external_meeting_id).first()
        if existing_meeting:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Wispr meeting ID '{payload.external_meeting_id}' has already been imported as Visit #{existing_meeting.id}."
            )

    # 3. Backend Consent Enforcement (Correction 1)
    # For full consultation, patient consent MUST be affirmatively given
    if payload.mode == "full_consultation" and payload.consent_status != "given":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Patient consent is strictly mandatory for full consultation recording or audio/transcript ingestion."
        )

    # 4. Create visit
    visit = Visit(
        patient_id=payload.patient_id,
        nurse_name=payload.nurse_name,
        mode=payload.mode,
        consent_status=payload.consent_status,
        external_meeting_id=payload.external_meeting_id,
        status="draft"
    )
    db.add(visit)
    db.flush()

    # 4. Log initial audit entry
    log = AuditLog(
        visit_id=visit.id,
        action="visit_created",
        actor=payload.nurse_name,
        revision=1,
        details={"mode": payload.mode, "consent_status": payload.consent_status, "external_meeting_id": payload.external_meeting_id}
    )
    db.add(log)
    db.commit()
    db.refresh(visit)
    return visit


@router.get("/{visit_id}", response_model=VisitRead)
def get_visit(visit_id: int, db: Session = Depends(get_db)):
    """Retrieve complete visit details including transcript, clinical record, and care tasks."""
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Visit {visit_id} not found")
    return visit
