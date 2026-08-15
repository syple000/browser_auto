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

`miaoshou_erp_publish` 当前按顺序执行：打开创建产品弹窗、引用并确认 `CXVLT` 模板、选择美国站、选择“2个工作日内发货”、选择运费模板“运费”和发货仓库“自建仓 / 库存维护”、填写中英文标题、上传产品素材图、为规格一新增白色并上传 3 张图片、填写主货号 `CXVLT0878`、选择规格二的 S/M/L/XL/XXL、选择尺码表 `CXVLT`，将全部 SKU 的申报价批量设置为 `100`，最后点击“确定创建”。所有 Action 共用同一个 MCP 客户端和浏览器页面；任一步超时、字段未按预期更新、服务端返回创建失败或创建弹窗未关闭，都会抛出带步骤名的 `WorkflowExecutionError`。

流程默认使用以下图片，也可以通过 `execute(client, image_path=...)` 指定其他路径：

```text
C:\Users\syple\Desktop\微信图片_20250316162351.jpg
C:\Users\syple\Desktop\微信图片_20250316162351 - 副本.jpg
```

Playwright 扩展模式目前会拒绝 `DOM.setFileInputFiles`。流程因此读取指定文件的字节，并只向产品素材图对应的 `input[name="uploadImgFile"]` 派发文件变更事件；上传后还会等待素材区域重新渲染，以确认页面确实接收了图片。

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
