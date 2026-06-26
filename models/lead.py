
from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional, List
from enum import Enum

class LeadRoute(str, Enum):
    INCOMPLETE = "INCOMPLETE"
    LOW_CONTEXT = "LOW_CONTEXT"
    QUALIFIED = "QUALIFIED"

class PriorityTier(str, Enum):
    HOT = "Hot"
    WARM = "Warm"
    COLD = "Cold"


class LeadInput(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    company_name: Optional[str] = None
    job_title: Optional[str] = None
    phone: Optional[str] = None
    company_size: Optional[str] = None
    budget_range: Optional[str] = None
    message: Optional[str] = None

class NormalizedLead(BaseModel):
    full_name: str
    email: str
    company_name: str
    job_title: str
    phone: str
    company_size: str
    budget_range: str
    message: str
    route: LeadRoute
    missing_fields: List[str]
    message_length: int
    received_at: str

class AIResult(BaseModel):
    lead_score:int
    priority_tier: PriorityTier
    intent_summary: str
    suggested_opener:str
    red_flags: List[str]
    ai_success:bool
    ai_error:Optional[str] = None

class EnrichedLead(BaseModel):
    full_name: str
    email: str
    company_name: str
    job_title: str
    phone: str
    company_size: str
    budget_range: str
    message: str
    received_at: str
    ai: AIResult

class WebhookResponse(BaseModel):
    status: str
    priority_tier: Optional[str] = None
    lead_score: Optional[int] = None
    next_step: str
    details: Optional[str] = None

