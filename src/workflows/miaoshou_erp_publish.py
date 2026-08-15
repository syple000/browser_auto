"""Miaoshou ERP publish workflow."""

import asyncio
import re
import sys

from wrappers.mcp import Action, MCPError, MCPResult, PlaywrightMCPClient

MIAOSHOU_ERP_URL = "https://erp.91miaoshou.com/pddkj_choice/collect_box/items"
CREATE_PRODUCT_TEXT = "创建产品"
CREATE_DIALOG_READY_TEXT = "确定创建"
ELEMENT_WAIT_TIMEOUT_SECONDS = 30.0
ELEMENT_POLL_INTERVAL_SECONDS = 1.0


class WorkflowExecutionError(RuntimeError):
    """A named workflow step did not complete as expected."""

    def __init__(self, step: str, message: str) -> None:
        self.step = step
        super().__init__(f"步骤“{step}”执行失败：{message}")


async def execute(client: PlaywrightMCPClient) -> list[MCPResult]:
    results = [
        await _run_step(
            "打开妙手 ERP 采集箱",
            Action("browser_navigate", {"url": MIAOSHOU_ERP_URL}),
            client,
        )
    ]

    find_result, target = await _wait_for_button(
        client,
        label=CREATE_PRODUCT_TEXT,
        step="等待创建产品按钮加载",
    )
    results.append(find_result)

    results.append(
        await _run_step(
            "点击创建产品按钮",
            Action(
                "browser_click",
                {"element": "创建产品按钮", "target": target},
            ),
            client,
        )
    )

    dialog_result, _ = await _wait_for_button(
        client,
        label=CREATE_DIALOG_READY_TEXT,
        step="确认创建产品弹窗加载完成",
    )
    results.append(dialog_result)
    return results


async def _run_step(
    step: str,
    action: Action,
    client: PlaywrightMCPClient,
) -> MCPResult:
    try:
        return await action.execute(client)
    except Exception as exc:
        raise WorkflowExecutionError(step, str(exc)) from exc


async def _wait_for_button(
    client: PlaywrightMCPClient,
    *,
    label: str,
    step: str,
) -> tuple[MCPResult, str]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + ELEMENT_WAIT_TIMEOUT_SECONDS
    last_error: MCPError | None = None

    while True:
        try:
            result = await Action("browser_find", {"text": label}).execute(client)
            target = _extract_button_ref(result.text, label)
            if target is not None:
                return result, target
        except MCPError as exc:
            last_error = exc

        remaining = deadline - loop.time()
        if remaining <= 0:
            detail = f"等待可见按钮“{label}”超过 {ELEMENT_WAIT_TIMEOUT_SECONDS:g} 秒"
            if last_error is not None:
                detail += f"；最后一次 MCP 错误：{last_error}"
            raise WorkflowExecutionError(step, detail) from last_error
        await asyncio.sleep(min(ELEMENT_POLL_INTERVAL_SECONDS, remaining))


def _extract_button_ref(snapshot: str, label: str) -> str | None:
    pattern = rf'button "{re.escape(label)}"[^\n]*\[ref=([^\]\s]+)\]'
    match = re.search(pattern, snapshot)
    return match.group(1) if match is not None else None


async def main() -> None:
    try:
        async with PlaywrightMCPClient() as client:
            await execute(client)
    except WorkflowExecutionError as exc:
        print(f"流程执行失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    asyncio.run(main())
