from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace

import pytest

from wrappers.mcp import (
    Action,
    MCPConnectionError,
    MCPToolError,
    PlaywrightMCPClient,
)


class FakeMCPClient:
    def __init__(self, result) -> None:
        self.result = result
        self.calls = []

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return self.result


def text(value: str):
    return SimpleNamespace(type="text", text=value)


def test_client_loads_token_from_workspace_dotenv(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("PLAYWRIGHT_MCP_EXTENSION_TOKEN", raising=False)
    (tmp_path / ".env").write_text(
        "PLAYWRIGHT_MCP_EXTENSION_TOKEN=test-token\n",
        encoding="utf-8",
    )

    client = PlaywrightMCPClient(workspace=tmp_path)

    assert client.extension_token == "test-token"
    assert os.environ["PLAYWRIGHT_MCP_EXTENSION_TOKEN"] == "test-token"


def test_action_sends_instruction_and_receives_data() -> None:
    sdk_client = FakeMCPClient(
        SimpleNamespace(
            content=[text("page content")],
            structured_content={"url": "https://example.com"},
            is_error=False,
        )
    )
    client = PlaywrightMCPClient()
    client._client = sdk_client
    action = Action("browser_navigate", {"url": "https://example.com"})

    result = asyncio.run(action.execute(client))

    assert sdk_client.calls == [("browser_navigate", {"url": "https://example.com"})]
    assert result.text == "page content"
    assert result.data == {"url": "https://example.com"}


def test_mcp_error_result_is_raised() -> None:
    client = PlaywrightMCPClient()
    client._client = FakeMCPClient(
        SimpleNamespace(
            content=[text("bad arguments")],
            structured_content=None,
            is_error=True,
        )
    )

    with pytest.raises(MCPToolError, match="bad arguments"):
        asyncio.run(Action("unknown", {}).execute(client))


def test_send_requires_connection() -> None:
    client = PlaywrightMCPClient()
    with pytest.raises(MCPConnectionError, match="not connected"):
        asyncio.run(client.send("browser_snapshot"))
