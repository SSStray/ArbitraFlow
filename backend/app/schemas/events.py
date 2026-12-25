from enum import StrEnum

from .domain import AudienceScope, StrictModel


class EventType(StrEnum):
    RUN_STARTED = "RUN_STARTED"
    STEP_STARTED = "STEP_STARTED"
    STEP_FINISHED = "STEP_FINISHED"
    EVIDENCE_CARD = "EVIDENCE_CARD"
    PROVISIONAL_DRAFT = "PROVISIONAL_DRAFT"
    HUMAN_INTERRUPT = "HUMAN_INTERRUPT"
    FINAL_COMMITTED = "FINAL_COMMITTED"
    RUN_FINISHED = "RUN_FINISHED"
    RUN_ERROR = "RUN_ERROR"


class LedgerEvent(StrictModel):
    id: int
    type: EventType
    audience_scope: AudienceScope
    payload: dict
    timestamp: str

    def sse(self):
        return f"id: {self.id}\nevent: {self.type}\ndata: {self.model_dump_json()}\n\n"
