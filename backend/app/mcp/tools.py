from app.harness.context_lens import ContextLens
from app.harness.profile import READ_TOOLS, AgentProfile, ScopeViolationError
from app.schemas.domain import AudienceScope as A
from app.schemas.domain import CaseState, PartyRole


class ReadOnlyTools:
    def __init__(self, rag):
        self.rag = rag

    def policy_search(self, query, as_of=None, k=4):
        return {c.id: c.text for c in self.rag.search(query, as_of=as_of, k=k)}

    def read_case(self, name, scope, case):
        # These read-only clients can inspect closed cases, unlike intake agents.
        scopes = {scope}
        if scope == A.ADMIN_AUDIT:
            scopes.update(role.scope for role in PartyRole)
        profile = AgentProfile(
            "case_reader",
            frozenset(CaseState),
            frozenset(scopes),
            READ_TOOLS | {"case_summary"},
        )
        profile.check(scope, state=case["state"], tool=name)
        evidence = [r["item"] for r in case["evidence"]]
        if name == "case_summary":
            visible = self._metadata(profile, scope, evidence)
            return {
                **{key: case[key] for key in ("id", "state", "status", "initiator")},
                "evidence_count": len(visible),
            }
        return self.call_tool(
            name,
            {},
            profile=profile,
            scope=scope,
            state=case["state"],
            order=case["snapshot"],
            evidence=evidence,
        )

    @staticmethod
    def _metadata(profile, scope, evidence):
        sources = [dict(e, kind_of_source="evidence") for e in evidence]
        if scope == A.ADMIN_AUDIT:
            return [
                item
                for role in PartyRole
                for item in ContextLens.assemble(profile, role.scope, sources)
            ]
        return ContextLens.assemble(profile, scope, sources)

    def list_tools(self, profile):
        return [
            {
                "name": name,
                "description": name.replace("_", " "),
                "annotations": {"readOnlyHint": True},
                "inputSchema": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {"query": {"type": "string"}}
                    if name == "policy_search"
                    else {},
                    "required": ["query"] if name == "policy_search" else [],
                },
            }
            for name in sorted(
                READ_TOOLS & profile.allowed_tools - profile.forbidden_actions
            )
        ]

    def call_tool(self, name, arguments, *, profile, scope, state, order, evidence):
        profile.check(scope, state=state, tool=name)
        if name not in READ_TOOLS:
            raise ScopeViolationError("unknown tool")
        if name == "policy_search":
            if (
                set(arguments) != {"query"}
                or not isinstance(arguments["query"], str)
                or len(arguments["query"]) > 500
            ):
                raise ValueError("query required")
            return self.policy_search(arguments["query"])
        if arguments:
            raise ValueError("unexpected arguments")
        if name == "evidence_metadata":
            return self._metadata(profile, scope, evidence)
        if name == "order_lookup":
            return {
                k: order[k]
                for k in ("title", "category", "order_amount", "requested_amount")
            }
        return {
            k: order[k]
            for k in (
                "tracking",
                "expected_weight_g",
                "shipped_weight_g",
                "pickup_at",
                "delivered_at",
            )
        }
