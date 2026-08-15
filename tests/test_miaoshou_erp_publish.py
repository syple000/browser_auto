import asyncio
from collections import defaultdict
from types import SimpleNamespace

import pytest

import workflows.miaoshou_erp_publish as workflow
from workflows.miaoshou_erp_publish import (
    CREATE_DIALOG_READY_TEXT,
    CREATE_PRODUCT_TEXT,
    MIAOSHOU_ERP_URL,
    WorkflowExecutionError,
    execute,
)
from wrappers.mcp import PlaywrightMCPClient

CREATE_BUTTON_REF = "f1e260"
DIALOG_BUTTON_REF = "f1e1547"


class FakeMCPClient:
    def __init__(self, *, ready_after: int = 0, fail_find: bool = False) -> None:
        self.calls = []
        self.ready_after = ready_after
        self.fail_find = fail_find
        self.find_attempts = defaultdict(int)

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        is_error = self.fail_find and name == "browser_find"
        text = name
        if name == "browser_find":
            label = arguments["text"]
            self.find_attempts[label] += 1
            if is_error:
                text = "snapshot unavailable"
            elif self.find_attempts[label] <= self.ready_after:
                text = f'No matches found for "{label}"'
            else:
                ref = CREATE_BUTTON_REF if label == CREATE_PRODUCT_TEXT else DIALOG_BUTTON_REF
                text = f'- button "{label}" [ref={ref}]'
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            structured_content=None,
            is_error=is_error,
        )


def make_client(tmp_path, transport: FakeMCPClient) -> PlaywrightMCPClient:
    client = PlaywrightMCPClient(workspace=tmp_path)
    client._client = transport
    return client


def test_workflow_waits_and_runs_actions_in_order(tmp_path) -> None:
    transport = FakeMCPClient()

    results = asyncio.run(execute(make_client(tmp_path, transport)))

    assert transport.calls == [
        ("browser_navigate", {"url": MIAOSHOU_ERP_URL}),
        ("browser_find", {"text": CREATE_PRODUCT_TEXT}),
        (
            "browser_click",
            {"element": "创建产品按钮", "target": CREATE_BUTTON_REF},
        ),
        ("browser_find", {"text": CREATE_DIALOG_READY_TEXT}),
    ]
    assert len(results) == 4


def test_workflow_polls_until_button_becomes_visible(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(workflow, "ELEMENT_POLL_INTERVAL_SECONDS", 0)
    transport = FakeMCPClient(ready_after=2)

    asyncio.run(execute(make_client(tmp_path, transport)))

    assert transport.find_attempts[CREATE_PRODUCT_TEXT] == 3
    assert transport.find_attempts[CREATE_DIALOG_READY_TEXT] == 3


def test_workflow_reports_element_timeout_with_step_name(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(workflow, "ELEMENT_WAIT_TIMEOUT_SECONDS", 0)
    transport = FakeMCPClient(ready_after=999)

    with pytest.raises(WorkflowExecutionError, match="等待创建产品按钮加载") as captured:
        asyncio.run(execute(make_client(tmp_path, transport)))

    assert "等待可见按钮“创建产品”超过 0 秒" in str(captured.value)


def test_workflow_preserves_last_mcp_error(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(workflow, "ELEMENT_WAIT_TIMEOUT_SECONDS", 0)
    transport = FakeMCPClient(fail_find=True)

    with pytest.raises(WorkflowExecutionError, match="最后一次 MCP 错误") as captured:
        asyncio.run(execute(make_client(tmp_path, transport)))

    assert "snapshot unavailable" in str(captured.value)
