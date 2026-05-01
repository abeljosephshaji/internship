from dataclasses import dataclass

from app.models import Severity, SignalIn


@dataclass(frozen=True)
class AlertDecision:
    severity: Severity
    route: str
    escalation_minutes: int


class AlertStrategy:
    def decide(self, signal: SignalIn) -> AlertDecision:
        raise NotImplementedError


class RdbmsAlertStrategy(AlertStrategy):
    def decide(self, signal: SignalIn) -> AlertDecision:
        return AlertDecision(Severity.P0, "pagerduty:dba-primary", 5)


class CacheAlertStrategy(AlertStrategy):
    def decide(self, signal: SignalIn) -> AlertDecision:
        return AlertDecision(Severity.P2, "slack:cache-ops", 30)


class QueueAlertStrategy(AlertStrategy):
    def decide(self, signal: SignalIn) -> AlertDecision:
        return AlertDecision(Severity.P1, "pagerduty:platform", 15)


class DefaultAlertStrategy(AlertStrategy):
    def decide(self, signal: SignalIn) -> AlertDecision:
        return AlertDecision(signal.severity_hint or Severity.P3, "slack:sre-triage", 60)


class AlertStrategyFactory:
    _strategies = {
        "RDBMS": RdbmsAlertStrategy(),
        "CACHE": CacheAlertStrategy(),
        "QUEUE": QueueAlertStrategy(),
        "ASYNC_QUEUE": QueueAlertStrategy(),
    }

    @classmethod
    def for_signal(cls, signal: SignalIn) -> AlertStrategy:
        return cls._strategies.get(signal.component_type.upper(), DefaultAlertStrategy())
