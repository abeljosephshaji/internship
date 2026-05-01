from app.models import RCAIn, WorkItemStatus


ALLOWED_TRANSITIONS: dict[WorkItemStatus, set[WorkItemStatus]] = {
    WorkItemStatus.OPEN: {WorkItemStatus.INVESTIGATING, WorkItemStatus.RESOLVED},
    WorkItemStatus.INVESTIGATING: {WorkItemStatus.RESOLVED, WorkItemStatus.OPEN},
    WorkItemStatus.RESOLVED: {WorkItemStatus.CLOSED, WorkItemStatus.INVESTIGATING},
    WorkItemStatus.CLOSED: set(),
}


class WorkflowError(ValueError):
    pass


class WorkItemState:
    def __init__(self, current: WorkItemStatus):
        self.current = current

    def validate_transition(self, target: WorkItemStatus, rca: RCAIn | None = None) -> None:
        if target == self.current:
            return
        if target not in ALLOWED_TRANSITIONS[self.current]:
            raise WorkflowError(f"invalid transition from {self.current} to {target}")
        if target == WorkItemStatus.CLOSED and rca is None:
            raise WorkflowError("RCA is mandatory before closing an incident")
