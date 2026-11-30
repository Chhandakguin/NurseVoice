"""
SBAR Handover Schemas.
Represents structured, objective clinical handovers:
Situation, Background, Assessment, Recommendation.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class SBARSection(BaseModel):
    title: str = Field(description="Section heading (e.g. Situation, Background, Assessment, Recommendation)")
    summary: str = Field(description="Narrative clinical synthesis")
    key_points: List[str] = Field(default_factory=list, description="Structured bullet items")


class SBARHandoverRead(BaseModel):
    modality: str = Field(description="'single_visit' or 'longitudinal_patient'")
    visit_id: Optional[int] = Field(default=None, description="Visit identifier if single-visit handover")
    patient_id: int = Field(description="Patient identifier")
    patient_name: str = Field(description="Patient full name")
    patient_uid: str = Field(description="Patient UID")
    generated_at: str = Field(description="ISO timestamp of handover generation")
    situation: SBARSection
    background: SBARSection
    assessment: SBARSection
    recommendation: SBARSection
    disclaimer: str = Field(
        default="Objective nursing synthesis only. Generated from verified clinical observations and documented care tasks. Refuses speculative medical diagnoses or unverified pharmacological modifications."
    )
