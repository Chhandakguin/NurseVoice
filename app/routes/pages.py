from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import os

from app.config import settings
from app.database import get_db
from app.security import assigned_patients, assigned_visits, clinical_scope, staff
from app.services.handover import measurements, verified
from app.models.patient import Patient
from app.models.visit import Visit

templates_dir = os.path.join(os.path.dirname(__file__), "..", "templates")
templates = Jinja2Templates(directory=templates_dir)

templates.env.globals.update(measurements=measurements, verified=verified, settings=settings)

router = APIRouter(include_in_schema=False)


@router.get("/dashboard", dependencies=[Depends(clinical_scope)])
def dashboard_page(request: Request, db: Session = Depends(get_db)):
    """Render the primary NurseVoice clinical dashboard."""
    patients = assigned_patients(db, request.state.user).all()
    recent_visits = assigned_visits(db, request.state.user).order_by(Visit.visit_date.desc()).limit(10).all()
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "patients": patients,
            "recent_visits": recent_visits,
            "page_title": "Dashboard — NurseVoice"
        }
    )


@router.get("/documentation", dependencies=[Depends(clinical_scope)])
def documentation_page(request: Request, patient_id: int = None, visit_id: int = None, mode: str = None, db: Session = Depends(get_db)):
    """Render the dual-mode voice documentation interface."""
    patients = assigned_patients(db, request.state.user).all()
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


@router.get("/patient/{patient_id}/history", dependencies=[Depends(clinical_scope)])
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


@router.get("/visit/{visit_id}/extraction", dependencies=[Depends(clinical_scope)])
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


@router.get("/visit/{visit_id}/verify", dependencies=[Depends(clinical_scope)])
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

@router.get("/api/patients/{patient_id}/history-data", dependencies=[Depends(clinical_scope)])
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


# ==============================================================================
# Informational & Policy Page Routes (Website Transparency)
# ==============================================================================

@router.get("/about")
def about_page(request: Request):
    """About NurseVoice, system architecture, and technology overview."""
    return templates.TemplateResponse(
        request=request,
        name="info/about.html",
        context={"page_title": "About NurseVoice — Voice-First Clinical Documentation"}
    )


@router.get("/user-guide")
def user_guide_page(request: Request):
    """Visual step-by-step documentation workflow guide for visiting nurses."""
    return templates.TemplateResponse(
        request=request,
        name="info/user_guide.html",
        context={"page_title": "Visiting Nurse User Guide — NurseVoice"}
    )


@router.get("/faq")
def faq_page(request: Request):
    """Frequently Asked Questions covering voice ingestion, units, and safeguards."""
    return templates.TemplateResponse(
        request=request,
        name="info/faq.html",
        context={"page_title": "Frequently Asked Questions — NurseVoice"}
    )


@router.get("/clinical-safety")
def clinical_safety_page(request: Request):
    """Comprehensive clinical safety, verification guardrails, and AI extraction oversight."""
    return templates.TemplateResponse(
        request=request,
        name="info/clinical_safety.html",
        context={"page_title": "Clinical Safety & Guardrails — NurseVoice"}
    )


@router.get("/privacy")
def privacy_policy_page(request: Request):
    """DPDP Act 2023 aligned privacy policy, local storage, and processing disclosure."""
    return templates.TemplateResponse(
        request=request,
        name="info/privacy.html",
        context={"page_title": "Privacy Policy & Data Processing — NurseVoice"}
    )


@router.get("/terms")
def terms_page(request: Request):
    """Terms and conditions of use, clinical responsibility, and service limitations."""
    return templates.TemplateResponse(
        request=request,
        name="info/terms.html",
        context={"page_title": "Terms & Conditions — NurseVoice"}
    )


@router.get("/cookies")
def cookie_policy_page(request: Request):
    """Audited cookie policy and browser storage disclosure."""
    return templates.TemplateResponse(
        request=request,
        name="info/cookies.html",
        context={"page_title": "Cookie Policy & Storage Disclosure — NurseVoice"}
    )


@router.get("/accessibility")
def accessibility_page(request: Request):
    """Accessibility statement, keyboard navigation, contrast, and motion preferences."""
    return templates.TemplateResponse(
        request=request,
        name="info/accessibility.html",
        context={"page_title": "Accessibility Statement — NurseVoice"}
    )


@router.get("/support")
def support_page(request: Request):
    """Technical support, troubleshooting, and verified project contact channel."""
    return templates.TemplateResponse(
        request=request,
        name="info/support.html",
        context={"page_title": "Contact & Support — NurseVoice"}
    )
