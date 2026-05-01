from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class Severity(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


class WorkItemStatus(StrEnum):
    OPEN = "OPEN"
    INVESTIGATING = "INVESTIGATING"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class SignalIn(BaseModel):
    component_id: str = Field(min_length=2, max_length=120)
    component_type: str = Field(min_length=2, max_length=80)
    message: str = Field(min_length=1, max_length=2000)
    severity_hint: Severity | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: dict[str, Any] = Field(default_factory=dict)


class RCAIn(BaseModel):
    start_time: datetime
    end_time: datetime
    root_cause_category: str = Field(min_length=2, max_length=120)
    fix_applied: str = Field(min_length=10, max_length=5000)
    prevention_steps: str = Field(min_length=10, max_length=5000)

    @field_validator("end_time")
    @classmethod
    def end_after_start(cls, end_time: datetime, info):
        start_time = info.data.get("start_time")
        if start_time and end_time < start_time:
            raise ValueError("end_time must be greater than or equal to start_time")
        return end_time


class StatusUpdateIn(BaseModel):
    status: WorkItemStatus
    rca: RCAIn | None = None


class WorkItemOut(BaseModel):
    id: UUID
    component_id: str
    component_type: str
    severity: Severity
    status: WorkItemStatus
    start_time: datetime
    updated_at: datetime
    signal_count: int
    mttr_seconds: int | None = None


class IncidentDetail(BaseModel):
    incident: WorkItemOut
    raw_signals: list[dict[str, Any]]
    rca: dict[str, Any] | None = None
