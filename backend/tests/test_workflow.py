from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.models import RCAIn, WorkItemStatus
from app.workflow import WorkItemState, WorkflowError


def test_closing_requires_rca():
    with pytest.raises(WorkflowError):
        WorkItemState(WorkItemStatus.RESOLVED).validate_transition(WorkItemStatus.CLOSED)


def test_closed_transition_accepts_complete_rca():
    rca = RCAIn(
        start_time=datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 5, 1, 9, 20, tzinfo=timezone.utc),
        root_cause_category="Database failover",
        fix_applied="Promoted replica and rebuilt broken writer node.",
        prevention_steps="Add failover runbook automation and replica lag alerting.",
    )
    WorkItemState(WorkItemStatus.RESOLVED).validate_transition(WorkItemStatus.CLOSED, rca)


def test_rca_end_time_cannot_precede_start_time():
    with pytest.raises(ValidationError):
        RCAIn(
            start_time=datetime(2026, 5, 1, 9, 20, tzinfo=timezone.utc),
            end_time=datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc),
            root_cause_category="Database failover",
            fix_applied="Promoted replica and rebuilt broken writer node.",
            prevention_steps="Add failover runbook automation and replica lag alerting.",
        )
