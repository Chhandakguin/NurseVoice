from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import os

from app.database import get_db
from app.services.handover import measurements, verified
from app.models.patient import Patient
from app.models.visit import Visit

templates_dir = os.path.join(os.path.dirname(__file__), "..", "templates")
templates = Jinja2Templates(directory=templates_dir)

templates.env.globals.update(measurements=measurements, verified=verified)

router = APIRouter(include_in_schema=False)


@router.get("/")
def dashboard_page(request: Request, db: Session = Depends(get_db)):
    """Render the primary NurseVoice clinical dashboard."""
    patients = db.query(Patient).all()
    recent_visits = db.query(Visit).order_by(Visit.visit_date.desc()).limit(10).all()
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "patients": patients,
            "recent_visits": recent_visits,
            "page_title": "Dashboard — NurseVoice"
        }
    )


@router.get("/documentation")
def documentation_page(request: Request, patient_id: int = None, visit_id: int = None, mode: str = None, db: Session = Depends(get_db)):
    """Render the dual-mode voice documentation interface."""
    patients = db.query(Patient).all()
    selected_patient = None
    if patient_id:
        selected_patient = db.query(Patient).filter(Patient.id == patient_id).first()
    draft = db.get(Visit, visit_id) if visit_id else None
    if visit_id and (not draft or draft.patient_id != patient_id or draft.mode != mode or draft.status != "draft"):
        raise HTTPException(409, "Draft does not match the selected encounter.")
    return templates.TemplateResponse(
        request=request,
        name="documentation.html",
        context={
            "patients": patients,
            "selected_patient": selected_patient,
            "draft": draft,
            "page_title": "Voice Documentation — NurseVoice"
        }
    )


@router.get("/patient/{patient_id}/history")
def patient_history_page(request: Request, patient_id: int, db: Session = Depends(get_db)):
    """Render the patient timeline, past visits, and trends."""
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    visits = (
        db.query(Visit)
        .filter(Visit.patient_id == patient_id)
        .order_by(Visit.visit_date.desc())
        .all()
    )

    finalized_visits = [v for v in visits if v.status == "finalized" and v.clinical_record
                        and v.clinical_record.confirmed_by_nurse and v.clinical_record.verification_status == "finalized"]
    latest_finalized_record = finalized_visits[0].clinical_record if finalized_visits else None

    # Retrieve all care tasks across patient's visits
    all_tasks = [task for visit in finalized_visits for task in visit.care_tasks if task.is_verified]

    return templates.TemplateResponse(
        request=request,
        name="patient_history.html",
        context={
            "patient": patient,
            "visits": visits,
            "finalized_visits": finalized_visits,
            "latest_record": latest_finalized_record,
            "all_tasks": all_tasks,
            "page_title": f"{patient.name} — Longitudinal Patient History"
        }
    )


@router.get("/visit/{visit_id}/extraction")
def visit_extraction_preview_page(request: Request, visit_id: int, db: Session = Depends(get_db)):
    """Render the clinical extraction preview with field evidence and ambiguity flags."""
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found")
    
    record = visit.clinical_record
    if not record:
        raise HTTPException(status_code=404, detail="Clinical record has not been extracted for this visit yet.")

    return templates.TemplateResponse(
        request=request,
        name="extraction_preview.html",
        context={
            "visit": visit,
            "record": record,
            "page_title": f"Visit #{visit.id} Extraction Preview — NurseVoice"
        },
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
    )


@router.get("/visit/{visit_id}/verify")
def visit_verification_page(request: Request, visit_id: int, db: Session = Depends(get_db)):
    """Render the interactive clinical verification workspace with voice corrections."""
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(status_code=404, detail="Visit not found")
    
    record = visit.clinical_record
    if not record:
        raise HTTPException(status_code=404, detail="Clinical record has not been extracted for this visit yet.")

    return templates.TemplateResponse(
        request=request,
        name="verification.html",
        context={
            "visit": visit,
            "record": record,
            "page_title": f"Visit #{visit.id} Clinical Verification — NurseVoice"
        },
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
    )

@router.get("/api/patients/{patient_id}/history-data")
def patient_history_data(patient_id: int, db: Session = Depends(get_db)):
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")
    visits = sorted(patient.visits, key=lambda visit: (visit.visit_date, visit.id), reverse=True)
    return {"patient_id": patient.id, "visits": [
        {"visit_id": visit.id, "date": visit.visit_date, "status": visit.status,
         "measurements": measurements(visit.clinical_record) if visit.status == "finalized"
         and visit.clinical_record and visit.clinical_record.confirmed_by_nurse
         and visit.clinical_record.verification_status == "finalized" else []}
        for visit in visits]}
