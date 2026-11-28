from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ReadingIn(BaseModel):
    barangay: str
    water_level_cm: float
    rainfall_mm: float = 0.0


class ReadingOut(BaseModel):
    id: int
    barangay: str
    water_level_cm: float
    rainfall_mm: float
    recorded_at: datetime

    class Config:
        from_attributes = True


class TriggerCheckIn(BaseModel):
    barangay: str
    event_description: Optional[str] = None


class TriggerCheckOut(BaseModel):
    barangay: str
    latest_water_level_cm: float
    threshold_breached: bool
    matched_similar_event: Optional[str] = None
    similar_event_tier: Optional[int] = None
    severity_tier: int
    payout_created: bool
    payout_amount: Optional[float] = None
    reasoning: str


class PolicyOut(BaseModel):
    id: int
    holder_name: str
    barangay: str
    coverage_amount: float
    trigger_water_level_cm: float
    active: bool

    class Config:
        from_attributes = True


class PayoutOut(BaseModel):
    id: int
    policy_id: int
    amount: float
    severity_tier: int
    trigger_reason: str
    created_at: datetime

    class Config:
        from_attributes = True
