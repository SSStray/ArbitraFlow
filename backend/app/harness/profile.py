from dataclasses import dataclass

from app.schemas.domain import AudienceScope as A
from app.schemas.domain import CaseState as S


class ScopeViolationError(PermissionError):
    pass


@dataclass(frozen=True)
class LoopBudget:
    max_repairs: int = 1
    max_turns: int = 8
    max_context_chars: int = 3200
    max_memory_chars: int = 600


@dataclass(frozen=True)
class AgentProfile:
    name: str
    allowed_states: frozenset[S] = frozenset()
    allowed_scopes: frozenset[A] = frozenset()
    allowed_tools: frozenset[str] = frozenset()
    forbidden_actions: frozenset[str] = frozenset(
        {"execute", "approve", "transition", "refund"}
    )
    budget: LoopBudget = LoopBudget()

    def check(self, scope, *, state=None, tool=None):
        if (
            scope not in self.allowed_scopes
            or (state is not None and state not in self.allowed_states)
            or (
                tool is not None
                and (tool not in self.allowed_tools or tool in self.forbidden_actions)
            )
        ):
            raise ScopeViolationError("outside agent capability")


READ_TOOLS = frozenset(
    {"order_lookup", "logistics_timeline", "evidence_metadata", "policy_search"}
)
INTAKE_STATES = frozenset(
    {S.INTAKE_INITIATOR, S.INTAKE_COUNTERPARTY, S.EVIDENCE_COLLECTION}
)


def intake_profile(role):
    return AgentProfile("intake", INTAKE_STATES, frozenset({role.scope}), READ_TOOLS)


JUDGE = AgentProfile(
    "adjudicator",
    frozenset({S.ADJUDICATION_FROZEN}),
    frozenset({A.SHARED_FROZEN}),
    READ_TOOLS,
)
