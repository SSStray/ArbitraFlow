"""Official MCP transports over the same scoped tools as the REST adapter."""

from datetime import date
from typing import Annotated

from anyio import to_thread
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field

from app.config import Settings
from app.schemas.domain import AudienceScope as A
from app.schemas.domain import PartyRole
from app.workflows.service import DisputeOrchestrationService

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False)
CaseID = Annotated[str, Field(min_length=1, max_length=128)]
Role = Annotated[str, Field(pattern="^(ADMIN|BUYER|MERCHANT)$")]


def create_mcp_server(service: DisputeOrchestrationService) -> FastMCP:
    server = FastMCP(
        "DisputeFlow",
        stateless_http=True,
        json_response=True,
        streamable_http_path="/",
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[
                "localhost",
                "localhost:*",
                "127.0.0.1",
                "127.0.0.1:*",
                "[::1]:*",
                "testserver",
                "backend:8020",
            ],
            allowed_origins=service.settings.origins,
        ),
    )

    @server.tool(annotations=READ_ONLY)
    async def policy_search(
        query: Annotated[str, Field(min_length=1, max_length=500)],
        as_of: str | None = None,
        k: Annotated[int, Field(ge=1, le=50)] = 4,
    ) -> dict:
        """Search effective public policies on an optional ISO calendar date."""
        day = date.fromisoformat(as_of) if as_of else None
        return await to_thread.run_sync(service.tools.policy_search, query, day, k)

    def read(name, case_id, actor_role, bearer_token):
        scope = A.ADMIN_AUDIT if actor_role == "ADMIN" else PartyRole(actor_role).scope
        service.authorize(case_id, scope, bearer_token.removeprefix("Bearer "))
        case = service.detail(case_id, scope)
        return service.tools.read_case(name, scope, case)

    @server.tool(annotations=READ_ONLY)
    async def order_lookup(
        case_id: CaseID, actor_role: Role = "ADMIN", bearer_token: str = ""
    ) -> dict:
        """Read order amounts and product metadata for an authorized case."""
        return await to_thread.run_sync(
            read, "order_lookup", case_id, actor_role, bearer_token
        )

    @server.tool(annotations=READ_ONLY)
    async def logistics_timeline(
        case_id: CaseID, actor_role: Role = "ADMIN", bearer_token: str = ""
    ) -> dict:
        """Read the order's logistics timeline."""
        return await to_thread.run_sync(
            read, "logistics_timeline", case_id, actor_role, bearer_token
        )

    @server.tool(annotations=READ_ONLY)
    async def evidence_metadata(
        case_id: CaseID, actor_role: Role = "ADMIN", bearer_token: str = ""
    ) -> list[dict]:
        """List scoped evidence metadata, excluding raw content and storage keys."""
        return await to_thread.run_sync(
            read, "evidence_metadata", case_id, actor_role, bearer_token
        )

    @server.tool(annotations=READ_ONLY)
    async def case_summary(
        case_id: CaseID, actor_role: Role = "ADMIN", bearer_token: str = ""
    ) -> dict:
        """Read case state and scoped evidence count."""
        return await to_thread.run_sync(
            read, "case_summary", case_id, actor_role, bearer_token
        )

    return server


class MCPMount:
    """Accept both /mcp and /mcp/ without redirecting a streaming POST."""

    async def __call__(self, scope, receive, send):
        if scope["path"] == scope.get("root_path", "") + "/mcp":
            scope = dict(scope, path=scope["path"] + "/", root_path=scope["path"])
        await scope["app"].state.mcp_http(scope, receive, send)


if __name__ == "__main__":
    service = DisputeOrchestrationService(Settings())
    try:
        create_mcp_server(service).run(transport="stdio")
    finally:
        service.close()
