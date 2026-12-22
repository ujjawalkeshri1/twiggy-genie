"""Real MCP client used by the Genie agent: Streamable HTTP to /mcp with the user's bearer token."""
import json
from contextlib import asynccontextmanager
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def _payload(result) -> dict[str, Any]:
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    for content in result.content:
        if getattr(content, "type", None) == "text":
            try:
                value = json.loads(content.text)
                return value if isinstance(value, dict) else {"result": value}
            except json.JSONDecodeError:
                return {"error": content.text} if getattr(result, "isError", False) else {"text": content.text}
    return {"error": "MCP returned no result"}


class McpToolClient:
    def __init__(self, session: ClientSession):
        self.session = session

    async def list_tools(self) -> list[dict[str, Any]]:
        tools = await self.session.list_tools()
        return [
            {"name": t.name, "description": t.description or "", "input_schema": t.inputSchema}
            for t in tools.tools
        ]

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return _payload(await self.session.call_tool(name, arguments))


@asynccontextmanager
async def mcp_session(base_url: str, token: str):
    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client(f"{base_url}/mcp", headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield McpToolClient(session)


async def execute_mcp_tool(base_url: str, token: str, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """One-off tool call (kept from the original project)."""
    async with mcp_session(base_url, token) as client:
        return await client.call(name, arguments)
