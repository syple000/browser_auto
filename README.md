# Browser Auto

项目分为 MCP 封装和业务流程：

```text
src/
├── wrappers/
│   └── mcp.py                     # Playwright MCP 方法封装
└── workflows/
    └── miaoshou_erp_publish.py    # 妙手 ERP 发布流程
```

`wrappers/mcp.py` 只负责 MCP 建联、指令传输和结果接收。业务步骤放在对应的 workflow 中。

`miaoshou_erp_publish` 当前按顺序执行：打开妙手 ERP 页面、等待“创建产品”出现、获取精确 ref、点击按钮、等待“确定创建”出现。所有 Action 共用同一个 MCP 客户端和浏览器页面；任一步超时或结果不符合预期都会抛出带步骤名的 `WorkflowExecutionError`。

## 安装

```powershell
uv sync
```

在项目根目录创建 `.env`：

```dotenv
PLAYWRIGHT_MCP_EXTENSION_TOKEN=你的扩展token
```

客户端会自动读取该文件，系统中已有的同名环境变量优先。`.env` 已被 Git 忽略。

## 运行妙手 ERP 发布流程

```powershell
uv run python .\examples\simple.py
```

Python 调用方式：

```python
import asyncio

from workflows.miaoshou_erp_publish import execute
from wrappers.mcp import PlaywrightMCPClient


async def main():
    async with PlaywrightMCPClient() as client:
        results = await execute(client)
        for result in results:
            print(result.text)


asyncio.run(main())
```

## 直接调用 MCP 方法

```python
from wrappers.mcp import Action

action = Action("工具名称", {"参数": "值"})
result = await action.execute(client)

print(result.text)
print(result.data)
```

查看当前 MCP 服务支持的指令：

```python
tools = await client.list_tools()
```
