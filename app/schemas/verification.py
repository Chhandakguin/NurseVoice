from typing import Optional, Any, Dict, List
from pydantic import BaseModel, Field


class VerifyItemPayload(BaseModel):
    expected_revision: int = Field(..., description="Current record revision for atomic concurrency check")
    item_category: str = Field(..., description="vital, symptom, observation, procedure, medication, care_task, ambiguity")
    item_key: str = Field(..., description="Identifier or field name of the item being confirmed")
    acknowledge_extreme: bool = Field(False, description="Whether an extreme reading ambiguity is explicitly confirmed as genuine")


class VerifyAllPayload(BaseModel):
    expected_revision: int = Field(..., description="Current record revision for atomic concurrency check")
    nurse_signature: Optional[str] = Field(None, description="Nurse electronic acknowledgment")


class ClarificationPayload(BaseModel):
    expected_revision: int = Field(..., description="Current record revision for atomic concurrency check")
    field: str = Field(..., description="Ambiguous field or missing field being answered")
    value: Optional[str] = Field(None, description="Clinical value or explicit 'Not Measured' / 'Not Assessed'")
    not_measured: bool = Field(False, description="Whether vital was explicitly unmeasured during visit")
    clinical_rationale: Optional[str] = Field(None, description="Reason if vital was not measured")


class CorrectionPreviewPayload(BaseModel):
    command_text: str = Field(..., min_length=1, description="Spoken or typed conversational correction command")


class CorrectionApplyPayload(BaseModel):
    expected_revision: int = Field(..., description="Current record revision for atomic concurrency check")
    command_text: str = Field(..., min_length=1, description="Spoken or typed conversational correction command")
    preview_confirmed: bool = Field(True, description="Nurse affirmative confirmation of previewed change")


class CareTaskCompletePayload(BaseModel):
    expected_revision: int = Field(..., description="Current record revision for atomic concurrency check")


class FinalizePayload(BaseModel):
    expected_revision: int = Field(..., description="Affirmative confirmation of exact current revision")
    nurse_notes: Optional[str] = Field(None, description="Closing summary notes")
