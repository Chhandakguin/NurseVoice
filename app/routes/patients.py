from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.security import assigned_patients, staff
from app.models.auth import PatientAssignment
from app.models.patient import Patient
from app.schemas.patient import PatientRead, PatientCreate, PatientSummary

router = APIRouter(prefix="/api/patients", tags=["Patients"])


@router.get("", response_model=List[PatientSummary])
def list_patients(db: Session = Depends(get_db), user=Depends(staff)):
    """List all synthetic patient profiles with visit counts."""
    patients = assigned_patients(db, user).all()
    summaries = []
    for p in patients:
        latest_visit = p.visits[0].visit_date if p.visits else None
        summaries.append(PatientSummary(
            id=p.id,
            patient_uid=p.patient_uid,
            name=p.name,
            age=p.age,
            gender=p.gender,
            conditions=p.conditions,
            allergies=p.allergies,
            visit_count=len(p.visits),
            latest_visit_date=latest_visit
        ))
    return summaries


@router.get("/{patient_id}", response_model=PatientRead)
def get_patient(patient_id: int, db: Session = Depends(get_db)):
    """Retrieve full demographic details for a specific patient."""
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Patient {patient_id} not found")
    return patient


@router.post("", response_model=PatientRead, status_code=status.HTTP_201_CREATED)
def create_patient(payload: PatientCreate, db: Session = Depends(get_db), user=Depends(staff)):
    """Register a new synthetic patient."""
    if payload.patient_uid.startswith("SYN-PAT-"):
        raise HTTPException(400, "Reserved synthetic patient UID.")
    existing = db.query(Patient).filter(Patient.patient_uid == payload.patient_uid).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Patient UID '{payload.patient_uid}' already exists")

    patient = Patient(
        patient_uid=payload.patient_uid,
        name=payload.name,
        age=payload.age,
        gender=payload.gender,
        phone=payload.phone,
        address=payload.address,
        conditions=payload.conditions,
        allergies=payload.allergies,
        attending_physician=payload.attending_physician,
        emergency_contact=payload.emergency_contact
    )
    db.add(patient)
    db.flush()
    db.add(PatientAssignment(user_id=user.id, patient_id=patient.id))
    db.commit()
    db.refresh(patient)
    return patient
