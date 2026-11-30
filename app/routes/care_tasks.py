"""
Care Task Management Routes.

Provides:
- POST /api/care-tasks/{task_id}/toggle: Toggle care task completion status (is_completed) with audit logging.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.care_task import CareTask
from app.models.audit_log import AuditLog

router = APIRouter(prefix="/api/care-tasks", tags=["Care Tasks"])


@router.post("/{task_id}/toggle")
def toggle_care_task_completion(task_id: int, db: Session = Depends(get_db)):
    """
    Toggles completion state of a nursing care task independently of finalized clinical notes.
    """
    task = db.query(CareTask).filter(CareTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Care task #{task_id} not found.")

    new_state = not task.is_completed
    task.is_completed = new_state

    audit = AuditLog(
        visit_id=task.visit_id,
        action="care_task_toggled",
        actor="Visiting Nurse",
        revision=1,
        details={
            "task_id": task.id,
            "description": task.description,
            "is_completed": task.is_completed
        }
    )
    db.add(audit)
    db.commit()
    db.refresh(task)

    return {
        "status": "success",
        "task_id": task.id,
        "is_completed": task.is_completed,
        "description": task.description
    }
