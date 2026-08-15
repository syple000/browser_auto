"""Playwright MCP connection, transport, and action wrapper."""

from __future__ import annotations

import os
import shutil
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from dotenv import load_dotenv

MCP_ACTION_TIMEOUT_MS = 30_000


class MCPError(Exception):
    """Base MCP client error."""


class MCPConnectionError(MCPError):
    """The Playwright MCP process could not be started or negotiated."""


class MCPToolError(MCPError):
    """A Playwright MCP tool returned an error result."""

    def __init__(self, tool_name: str, message: str) -> None:
        self.tool_name = tool_name
        self.tool_message = message
        super().__init__(f"Playwright MCP tool {tool_name!r} failed: {message}")


@dataclass(frozen=True, slots=True)
class MCPResult:
    """Data received from an MCP tool call."""

    content: tuple[Any, ...]
    data: Any = None

    @property
    def text(self) -> str:
        return "\n".join(
            str(block.text)
            for block in self.content
            if getattr(block, "type", None) == "text" and hasattr(block, "text")
        )


class PlaywrightMCPClient:
    """Start Playwright MCP and exchange tool calls over stdio."""

    def __init__(
        self,
        extension_token: str | None = None,
        workspace: str | Path | None = None,
    ) -> None:
        self.workspace = Path(workspace or Path.cwd()).resolve()
        load_dotenv(self.workspace / ".env", override=False)
        self.extension_token = extension_token or os.environ.get("PLAYWRIGHT_MCP_EXTENSION_TOKEN")
        self._stack: AsyncExitStack | None = None
        self._client: Any = None

    async def __aenter__(self) -> Self:
        executable = shutil.which("npx")
        if executable is None:
            raise MCPConnectionError("npx was not found; install Node.js first")

        try:
            from mcp import Client
            from mcp.client.stdio import StdioServerParameters, stdio_client
        except ImportError as exc:
            raise MCPConnectionError("mcp is not installed; run: uv sync") from exc

        environment = None
        if self.extension_token:
            environment = {"PLAYWRIGHT_MCP_EXTENSION_TOKEN": self.extension_token}

        parameters = StdioServerParameters(
            command=executable,
            args=[
                "-y",
                "@playwright/mcp@latest",
                "--extension",
                "--timeout-action",
                str(MCP_ACTION_TIMEOUT_MS),
            ],
            env=environment,
            cwd=self.workspace,
        )

        stack = AsyncExitStack()
        try:
            self._client = await stack.enter_async_context(Client(stdio_client(parameters)))
        except Exception as exc:
            await stack.aclose()
            self._client = None
            raise MCPConnectionError(f"failed to connect to Playwright MCP: {exc}") from exc

        self._stack = stack
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        stack, self._stack = self._stack, None
        self._client = None
        if stack is not None:
            await stack.aclose()

    async def list_tools(self) -> list[str]:
        client = self._connected_client()
        result = await client.list_tools()
        return [tool.name for tool in result.tools]

    async def send(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> MCPResult:
        if not tool_name:
            raise ValueError("tool_name must not be empty")

        client = self._connected_client()
        result = await client.call_tool(tool_name, arguments or {})
        response = MCPResult(
            content=tuple(result.content),
            data=getattr(result, "structured_content", None),
        )
        if result.is_error:
            raise MCPToolError(tool_name, response.text or "unknown MCP error")
        return response

    def _connected_client(self) -> Any:
        if self._client is None:
            raise MCPConnectionError("Playwright MCP is not connected")
        return self._client


@dataclass(slots=True)
class Action:
    """One MCP tool call that can be executed independently."""

    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)

    async def execute(self, client: PlaywrightMCPClient) -> MCPResult:
        return await client.send(self.tool_name, self.arguments)
