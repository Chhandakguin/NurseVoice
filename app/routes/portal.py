from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Patient, Visit
from app.routes.pages import templates
from app.security import portal_user
from app.services.patient_portal import patient_pdf, patient_visit, released_visits, trends

router = APIRouter(prefix="/patient", include_in_schema=False)


@router.get("/dashboard")
def dashboard(request: Request, user=Depends(portal_user), db: Session = Depends(get_db)):
    patient = db.get(Patient, user.patient_id)
    visits = [patient_visit(visit) for visit in released_visits(db, patient.id)]
    profile = {"name": patient.name, "uid": patient.patient_uid, "age": patient.age,
               "allergies": patient.allergies, "conditions": patient.conditions}
    return templates.TemplateResponse(request=request, name="patient_dashboard.html",
                                     context={"profile": profile, "visits": visits, "trends": trends(visits)})


@router.get("/visits/{visit_id}/pdf")
def report(visit_id: int, user=Depends(portal_user), db: Session = Depends(get_db)):
    visit = released_visits(db, user.patient_id).filter(Visit.id == visit_id).first()
    if not visit:
        raise HTTPException(404, "Released report not found.")
    return Response(patient_pdf(visit.patient.name, patient_visit(visit)), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="visit-{visit.id}.pdf"'})

