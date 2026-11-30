"""Current care task completion, independent of the signed-off clinical fields."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictBool
from sqlalchemy.orm import Session

from app.database import get_db, lock_visit
from app.models.audit_log import AuditLog
from app.models.care_task import CareTask

router = APIRouter(prefix="/api/patients", tags=["Care Tasks"])


class TaskCompletion(BaseModel):
    is_completed: StrictBool


@router.put("/{patient_id}/visits/{visit_id}/care-tasks/{task_id}/completion")
def set_completion(patient_id: int, visit_id: int, task_id: int, payload: TaskCompletion,
                   db: Session = Depends(get_db)):
    lock_visit(db, visit_id)
    task = db.get(CareTask, task_id)
    if not task or task.visit_id != visit_id or task.visit.patient_id != patient_id:
        raise HTTPException(404, "Care task not found for this encounter.")
    visit = task.visit
    record = visit.clinical_record
    if not task.is_verified or visit.status != "finalized" or not record or not record.confirmed_by_nurse or record.verification_status != "finalized":
        raise HTTPException(409, "Completion requires a verified task from a finalized record.")
    if task.is_completed != payload.is_completed:
        db.add(AuditLog(visit_id=visit.id, action="task_completion_updated", actor="Patient history workspace",
                        revision=record.record_revision, details={"task_id": task.id, "patient_id": patient_id,
                        "previous": task.is_completed, "is_completed": payload.is_completed}))
        task.is_completed = payload.is_completed
    db.commit()
    return {"status": "success", "task_id": task.id, "is_completed": task.is_completed}
