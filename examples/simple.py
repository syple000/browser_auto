import asyncio
import sys

from workflows.miaoshou_erp_publish import WorkflowExecutionError, execute
from wrappers.mcp import PlaywrightMCPClient


async def main() -> None:
    try:
        async with PlaywrightMCPClient() as client:
            results = await execute(client)
            print(f"流程执行成功，共完成 {len(results)} 个步骤")
    except WorkflowExecutionError as exc:
        print(f"流程执行失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    asyncio.run(main())
