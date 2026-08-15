"""Miaoshou ERP product creation workflow."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path

from wrappers.mcp import Action, MCPError, MCPResult, PlaywrightMCPClient

MIAOSHOU_ERP_URL = "https://erp.91miaoshou.com/pddkj_choice/collect_box/items"
IMAGE_PATH = Path(r"C:\Users\syple\Desktop\00.png")
SKU_IMAGE_PATHS = (
    Path(r"C:\Users\syple\Desktop\000.png"),
    Path(r"C:\Users\syple\Desktop\0000.png"),
    Path(r"C:\Users\syple\Desktop\01.png"),
)
CREATE_PRODUCT_TEXT = "创建产品"
CREATE_DIALOG_READY_TEXT = "确定创建"
TEMPLATE_NAME = "CXVLT"
TEMPLATE_CONFIRM_TEXT = "您确定引用此模板?"
SITE_NAME = "美国站"
SHIPPING_TIME = "2个工作日内发货"
PRODUCT_TITLE = "测试产品"
ENGLISH_TITLE = "test english title!!!!!!!!!!!!!!!!!"
COLOR_NAME = "白色"
MAIN_SKU = "CXVLT0878"
DECLARED_PRICE = "100"
SKU_DIMENSION_CM = "10"
SKU_WEIGHT_G = "100"
ELEMENT_WAIT_TIMEOUT_SECONDS = 60.0
ELEMENT_POLL_INTERVAL_SECONDS = 1.0


class WorkflowExecutionError(RuntimeError):
    """A named workflow step did not complete as expected."""

    def __init__(self, step: str, message: str) -> None:
        self.step = step
        super().__init__(f"步骤“{step}”执行失败：{message}")


async def execute(
    client: PlaywrightMCPClient,
    image_path: str | Path = IMAGE_PATH,
) -> list[MCPResult]:
    """Create one Miaoshou ERP product using a single MCP/browser session."""

    image = Path(image_path)
    if not image.is_file():
        raise WorkflowExecutionError("读取产品素材图", f"文件不存在：{image}")
    for sku_image in SKU_IMAGE_PATHS:
        if not sku_image.is_file():
            raise WorkflowExecutionError("读取规格一图片", f"文件不存在：{sku_image}")

    results: list[MCPResult] = []
    results.append(
        await _run_step(
            "打开妙手 ERP 采集箱",
            Action("browser_navigate", {"url": MIAOSHOU_ERP_URL}),
            client,
        )
    )

    found, target = await _wait_for_button(client, CREATE_PRODUCT_TEXT, "等待创建产品按钮")
    results.append(found)
    results.append(await _click_target(client, "点击创建产品按钮", "创建产品按钮", target))

    dialog, _ = await _wait_for_button(
        client,
        CREATE_DIALOG_READY_TEXT,
        "等待创建产品弹窗",
    )
    results.append(dialog)

    template, template_ref = await _wait_for_button(
        client,
        "引用模板",
        "等待引用模板按钮",
        last=True,
    )
    results.append(template)
    results.append(
        await _hover_target(
            client,
            "展开引用模板列表",
            "创建产品弹窗里的引用模板",
            template_ref,
        )
    )

    snapshot = await _run_step("读取模板列表", Action("browser_snapshot"), client)
    results.append(snapshot)
    template_item_ref = _extract_listitem_ref(snapshot.text, TEMPLATE_NAME)
    if template_item_ref is None:
        results.append(
            await _click_target(
                client,
                "展开引用模板列表",
                "创建产品弹窗里的引用模板",
                template_ref,
            )
        )
        snapshot, template_item_ref = await _wait_for_snapshot_ref(
            client,
            lambda text: _extract_listitem_ref(text, TEMPLATE_NAME),
            "等待 CXVLT 模板出现",
        )
        results.append(snapshot)

    results.append(await _click_target(client, "选择 CXVLT 模板", "CXVLT 模板", template_item_ref))

    confirmation, confirm_ref = await _wait_for_snapshot_ref(
        client,
        _extract_template_confirm_ref,
        "等待引用模板确认弹窗",
    )
    results.append(confirmation)
    results.append(
        await _click_target(
            client,
            "确认引用模板",
            "引用模板提示框里的确定按钮",
            confirm_ref,
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "等待模板应用完成",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const visible = [...document.querySelectorAll('[role="dialog"]')]
                            .some(el => el.getClientRects().length && el.textContent.includes('您确定引用此模板?'));
                        if (visible) throw new Error('模板确认弹窗仍然可见');
                        return true;
                    }"""
                },
            ),
        )
    )

    site, site_ref, site_checked = await _wait_for_site(client)
    results.append(site)
    if not site_checked:
        results.append(await _click_target(client, "选择美国站", "美国站复选框", site_ref))
    results.append(
        await _wait_for_action(
            client,
            "确认美国站已选中",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[type="checkbox"]')]
                            .find(el => el.closest('label, div')?.textContent.trim().includes('美国站'));
                        if (!input?.checked) throw new Error('美国站尚未选中');
                        return true;
                    }"""
                },
            ),
        )
    )

    shipping, shipping_ref = await _wait_for_find_ref(
        client,
        "美国承诺发货时效",
        _extract_shipping_ref,
        "等待美国承诺发货时效下拉框",
    )
    results.append(shipping)
    results.append(
        await _click_target(
            client,
            "打开发货时效下拉框",
            "美国承诺发货时效下拉框",
            shipping_ref,
        )
    )
    option, option_ref = await _wait_for_snapshot_ref(
        client,
        lambda text: _extract_listitem_ref(text, SHIPPING_TIME),
        "等待2个工作日内发货选项",
    )
    results.append(option)
    results.append(
        await _click_target(
            client,
            "选择2个工作日内发货",
            "2个工作日内发货选项",
            option_ref,
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "确认发货时效",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[placeholder="请选择"]')]
                            .find(el => el.value === '2个工作日内发货');
                        if (!input) throw new Error('发货时效尚未更新');
                        return true;
                    }"""
                },
            ),
        )
    )

    results.append(
        await _run_step(
            "定位运费模板下拉框",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[placeholder="请选择"]')]
                            .find(el => el.getClientRects().length && el.closest('.el-form-item')?.textContent.includes('运费模板'));
                        if (!input) throw new Error('运费模板下拉框不可见');
                        input.setAttribute('aria-label', '运费模板选择');
                        return true;
                    }"""
                },
            ),
            client,
        )
    )
    freight, freight_ref = await _wait_for_find_ref(
        client,
        "运费模板选择",
        lambda text: _extract_textbox_ref(text, "运费模板选择"),
        "等待运费模板下拉框",
    )
    results.append(freight)
    results.append(await _click_target(client, "打开运费模板列表", "运费模板选择", freight_ref))
    freight_option, freight_option_ref = await _wait_for_snapshot_ref(
        client,
        lambda text: _extract_listitem_ref(text, "运费"),
        "等待运费模板选项",
    )
    results.append(freight_option)
    results.append(
        await _click_target(client, "选择运费模板", "运费模板“运费”", freight_option_ref)
    )
    results.append(
        await _wait_for_action(
            client,
            "确认运费模板",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[placeholder="请选择"]')]
                            .find(el => el.getClientRects().length && el.closest('.el-form-item')?.textContent.includes('运费模板'));
                        if (input?.value !== '运费') throw new Error('运费模板尚未更新为“运费”');
                        return true;
                    }"""
                },
            ),
        )
    )

    results.append(
        await _run_step(
            "定位发货仓库下拉框",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[placeholder="请选择或输入搜索"]')]
                            .find(el => el.getClientRects().length && el.closest('.el-form-item')?.textContent.includes('发货仓库'));
                        if (!input) throw new Error('发货仓库下拉框不可见');
                        input.setAttribute('aria-label', '发货仓库选择');
                        return true;
                    }"""
                },
            ),
            client,
        )
    )
    warehouse, warehouse_ref = await _wait_for_find_ref(
        client,
        "发货仓库选择",
        lambda text: _extract_textbox_ref(text, "发货仓库选择"),
        "等待发货仓库下拉框",
    )
    results.append(warehouse)
    results.append(await _click_target(client, "打开发货仓库列表", "发货仓库选择", warehouse_ref))
    results.append(
        await _wait_for_action(
            client,
            "定位自建仓选项",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const item = [...document.querySelectorAll('[role="menuitem"]')]
                            .find(el => el.getClientRects().length && el.textContent.trim().includes('自建仓'));
                        if (!item) throw new Error('自建仓选项尚未出现');
                        item.setAttribute('aria-label', '发货仓库自建仓');
                        return true;
                    }"""
                },
            ),
        )
    )
    self_warehouse, self_warehouse_ref = await _wait_for_find_ref(
        client,
        "发货仓库自建仓",
        lambda text: _extract_role_ref(text, "menuitem", "发货仓库自建仓"),
        "等待自建仓选项",
    )
    results.append(self_warehouse)
    results.append(await _click_target(client, "选择自建仓", "发货仓库自建仓", self_warehouse_ref))
    results.append(
        await _wait_for_action(
            client,
            "定位库存维护选项",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const item = [...document.querySelectorAll('[role="menuitem"]')]
                            .find(el => el.getClientRects().length && el.textContent.trim().includes('库存维护'));
                        const checkbox = item?.querySelector('label.el-checkbox');
                        if (!checkbox) throw new Error('库存维护复选框尚未出现');
                        checkbox.setAttribute('role', 'checkbox');
                        checkbox.setAttribute('aria-label', '发货仓库库存维护');
                        return true;
                    }"""
                },
            ),
        )
    )
    inventory, inventory_ref = await _wait_for_find_ref(
        client,
        "发货仓库库存维护",
        lambda text: _extract_role_ref(text, "checkbox", "发货仓库库存维护"),
        "等待库存维护选项",
    )
    results.append(inventory)
    results.append(await _click_target(client, "选择库存维护", "库存维护复选框", inventory_ref))
    results.append(
        await _run_step(
            "关闭发货仓库列表",
            Action("browser_press_key", {"key": "Escape"}),
            client,
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "确认发货仓库",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const field = [...document.querySelectorAll('.el-form-item')]
                            .find(el => el.getClientRects().length && el.textContent.includes('发货仓库'));
                        if (!field?.textContent.includes('库存维护')) throw new Error('发货仓库尚未更新为“库存维护”');
                        return true;
                    }"""
                },
            ),
        )
    )

    for placeholder, value, name in (
        ("请输入产品标题", PRODUCT_TITLE, "产品标题"),
        ("请输入英语标题", ENGLISH_TITLE, "英语标题"),
    ):
        title, title_ref = await _wait_for_find_ref(
            client,
            placeholder,
            lambda text, expected=placeholder: _extract_textbox_ref(text, expected),
            f"等待{name}输入框",
        )
        results.append(title)
        results.append(
            await _run_step(
                f"填写{name}",
                Action(
                    "browser_type",
                    {"element": f"{name}输入框", "target": title_ref, "text": value},
                ),
                client,
            )
        )

    results.append(
        await _run_step(
            "确认标题填写结果",
            Action(
                "browser_evaluate",
                {
                    "function": f"""() => {{
                        const value = placeholder => [...document.querySelectorAll(`input[placeholder="${{placeholder}}"]`)]
                            .find(el => el.getClientRects().length)?.value;
                        if (value('请输入产品标题') !== {json.dumps(PRODUCT_TITLE, ensure_ascii=False)}) throw new Error('产品标题不正确');
                        if (value('请输入英语标题') !== {json.dumps(ENGLISH_TITLE, ensure_ascii=False)}) throw new Error('英语标题不正确');
                        return true;
                    }}"""
                },
            ),
            client,
        )
    )

    results.append(
        await _run_step(
            "定位产品素材图入口",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const tip = [...document.querySelectorAll('.img-tip-box')]
                            .find(el => el.getClientRects().length);
                        if (!tip) throw new Error('未找到可见的 .img-tip-box');
                        tip.setAttribute('role', 'button');
                        tip.setAttribute('aria-label', '添加产品素材图');
                        return true;
                    }"""
                },
            ),
            client,
        )
    )
    image_tip, image_tip_ref = await _wait_for_button(
        client,
        "添加产品素材图",
        "等待产品素材图入口",
    )
    results.append(image_tip)
    results.append(
        await _click_target(client, "点击产品素材图入口", "产品素材图 img-tip-box", image_tip_ref)
    )

    encoded = base64.b64encode(image.read_bytes()).decode("ascii")
    results.append(
        await _wait_for_action(
            client,
            "选择本地图片并上传",
            Action(
                "browser_evaluate",
                {"function": _image_upload_function(image.name, encoded)},
            ),
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "确认产品素材图已上传",
            Action("browser_evaluate", {"function": _image_uploaded_check()}),
        )
    )

    results.append(
        await _wait_for_action(
            client,
            "新增规格一",
            Action(
                "browser_run_code_unsafe",
                {
                    "code": f"""async (page) => {{
                        const addButton = page.locator('button.add-btn:visible')
                            .filter({{ hasText: '+ 新增' }})
                            .first();
                        await addButton.waitFor({{ state: 'visible' }});
                        await addButton.click();

                        const colorInput = page.locator('.color-table:visible')
                            .first()
                            .locator('input[placeholder="请选择或自定义颜色"]')
                            .first();
                        await colorInput.waitFor({{ state: 'visible' }});
                        await colorInput.click();

                        const popoverId = await colorInput.locator('..').getAttribute(
                            'aria-describedby'
                        );
                        if (!popoverId) throw new Error('颜色输入框没有关联弹层');
                        const popover = page.locator(
                            `[id="${{popoverId}}"]:visible`
                        );
                        await popover.waitFor({{ state: 'visible' }});
                        const color = popover.getByText(
                            {json.dumps(COLOR_NAME)},
                            {{ exact: true }}
                        );
                        await color.waitFor({{ state: 'visible' }});
                        await color.click();
                        return true;
                    }}"""
                },
            ),
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "确认规格一颜色",
            Action(
                "browser_evaluate",
                {
                    "function": f"""() => {{
                        const button = [...document.querySelectorAll('button')].find(el =>
                            el.getClientRects().length &&
                            el.textContent.trim() === {json.dumps(CREATE_DIALOG_READY_TEXT)}
                        );
                        let dialog = button?.__vue__;
                        while (dialog && dialog.$options?._scopeId !== 'data-v-7cd9b12c') {{
                            dialog = dialog.$parent;
                        }}
                        const color = dialog?.itemDetail?.saleAttributes
                            ?.find(attribute => attribute.name === '颜色')
                            ?.values?.[0]?.name;
                        if (color !== {json.dumps(COLOR_NAME)}) {{
                            throw new Error(`规格一颜色未写入页面数据：${{color || '空'}}`);
                        }}
                        return color;
                    }}"""
                },
            ),
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "定位规格一主货号输入框",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const tables = [...document.querySelectorAll('.jx-pro-virtual-table')];
                        const table = tables.find(el => {
                            const headers = [...el.querySelectorAll('.jx-pro-virtual-table__header-cell')]
                                .map(cell => cell.textContent.trim());
                            return headers.includes('图片') && headers.includes('主货号');
                        });
                        if (!table) throw new Error('规格一图片/主货号表格尚未出现');
                        const headers = [...table.querySelectorAll('.jx-pro-virtual-table__header-cell')];
                        const column = headers.findIndex(cell => cell.textContent.trim() === '主货号');
                        const row = [...table.querySelectorAll('.jx-pro-virtual-table__row')]
                            .find(el => el.querySelector('input'));
                        const cells = [...(row?.children || [])]
                            .filter(el => el.classList.contains('jx-pro-virtual-table__row-cell'));
                        const input = [...(cells[column]?.querySelectorAll('input') || [])]
                            .find(el => el.type === 'text' && !el.disabled);
                        if (!input) throw new Error('规格一新增行的主货号输入框尚未出现');
                        input.setAttribute('aria-label', '规格一主货号');
                        input.scrollIntoView({ block: 'center', inline: 'nearest' });
                        if (input.value) {
                            const setter = Object.getOwnPropertyDescriptor(
                                HTMLInputElement.prototype,
                                'value'
                            ).set;
                            setter.call(input, '');
                            input.dispatchEvent(new Event('input', { bubbles: true }));
                            input.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                        return true;
                    }"""
                },
            ),
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "填写规格一主货号",
            Action(
                "browser_evaluate",
                {
                    "function": f"""() => {{
                        const input = document.querySelector('input[aria-label="规格一主货号"]');
                        if (!input) throw new Error('已定位的规格一主货号输入框已失效');
                        const setter = Object.getOwnPropertyDescriptor(
                            HTMLInputElement.prototype,
                            'value'
                        ).set;
                        input.focus();
                        setter.call(input, {json.dumps(MAIN_SKU)});
                        input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        input.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        input.blur();
                        return input.value;
                    }}"""
                },
            ),
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "确认规格一主货号",
            Action(
                "browser_evaluate",
                {
                    "function": f"""() => {{
                        const values = [...document.querySelectorAll('.color-table input[type="text"]')]
                            .map(input => input.value).filter(Boolean);
                        if (!values.includes({json.dumps(MAIN_SKU)})) {{
                            throw new Error(`规格一主货号不正确：${{values.join(', ')}}`);
                        }}
                        return true;
                    }}"""
                },
            ),
        )
    )
    for image_number, sku_image in enumerate(SKU_IMAGE_PATHS, start=1):
        results.append(
            await _wait_for_action(
                client,
                f"定位第 {image_number} 张规格一图片入口",
                Action(
                    "browser_evaluate",
                    {
                        "function": """() => {
                            const box = [...document.querySelectorAll('.add-image-box')]
                                .find(el => el.getClientRects().length);
                            if (!box) throw new Error('规格一 add-image-box 尚未出现');
                            box.setAttribute('role', 'button');
                            box.setAttribute('aria-label', '规格一添加图片');
                            return true;
                        }"""
                    },
                ),
            )
        )
        add_image, add_image_ref = await _wait_for_button(
            client,
            "规格一添加图片",
            f"等待第 {image_number} 张规格一图片入口",
        )
        results.append(add_image)
        results.append(
            await _click_target(
                client,
                f"打开第 {image_number} 张规格一图片上传",
                "规格一添加图片",
                add_image_ref,
            )
        )
        sku_encoded = base64.b64encode(sku_image.read_bytes()).decode("ascii")
        results.append(
            await _wait_for_action(
                client,
                f"上传第 {image_number} 张规格一图片",
                Action(
                    "browser_evaluate",
                    {"function": _image_upload_function(sku_image.name, sku_encoded)},
                ),
            )
        )
        results.append(
            await _wait_for_action(
                client,
                f"确认第 {image_number} 张规格一图片已上传",
                Action(
                    "browser_evaluate",
                    {"function": _sku_images_uploaded_check(image_number)},
                ),
            )
        )
        image_warning = await _run_step(
            f"检查第 {image_number} 张规格一图片尺寸提示",
            Action("browser_find", {"text": "我知道了"}),
            client,
        )
        image_warning_ref = _extract_button_ref(image_warning.text, "我知道了")
        if image_warning_ref is not None:
            results.append(image_warning)
            results.append(
                await _click_target(
                    client,
                    f"关闭第 {image_number} 张规格一图片尺寸提示",
                    "规格一图片尺寸提示的我知道了按钮",
                    image_warning_ref,
                )
            )
            results.append(
                await _wait_for_action(
                    client,
                    f"确认第 {image_number} 张规格一图片尺寸提示已关闭",
                    Action(
                        "browser_evaluate",
                        {
                            "function": """() => {
                                const visible = [...document.querySelectorAll('[role="dialog"]')]
                                    .some(el => el.getClientRects().length && el.textContent.includes('上传图片像素要大于'));
                                if (visible) throw new Error('规格一图片尺寸提示仍然可见');
                                return true;
                            }"""
                        },
                    ),
                )
            )

    regular, regular_ref = await _wait_for_find_ref(
        client,
        "常规码",
        lambda text: _extract_role_ref(text, "radio", "常规码"),
        "等待规格二常规码",
    )
    results.append(regular)
    results.append(await _click_target(client, "选择规格二常规码", "规格二常规码", regular_ref))
    for size in ("S", "M", "L", "XL", "XXL"):
        results.append(
            await _wait_for_action(
                client,
                f"定位规格二尺码 {size}",
                Action(
                    "browser_evaluate",
                    {
                        "function": f"""() => {{
                            const field = [...document.querySelectorAll('.el-form-item')]
                                .find(el => el.getClientRects().length && el.textContent.includes('规格二'));
                            const input = [...(field?.querySelectorAll('input[type="checkbox"]') || [])]
                                .find(el => el.value === {json.dumps(size)});
                            const checkbox = input?.closest('label.el-checkbox');
                            if (!checkbox) throw new Error('尺码 {size} 尚未出现');
                            checkbox.setAttribute('role', 'checkbox');
                            checkbox.setAttribute('aria-label', '规格二尺码{size}');
                            return true;
                        }}"""
                    },
                ),
            )
        )
        size_item, size_ref = await _wait_for_find_ref(
            client,
            f"规格二尺码{size}",
            lambda text, expected=f"规格二尺码{size}": _extract_role_ref(
                text,
                "checkbox",
                expected,
            ),
            f"等待规格二尺码 {size}",
        )
        results.append(size_item)
        results.append(
            await _click_target(client, f"选择规格二尺码 {size}", f"规格二尺码{size}", size_ref)
        )

    results.append(
        await _wait_for_action(
            client,
            "确认规格二尺码",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const field = [...document.querySelectorAll('.el-form-item')]
                            .find(el => el.getClientRects().length && el.textContent.includes('规格二'));
                        const selected = [...(field?.querySelectorAll('input[type="checkbox"]') || [])]
                            .filter(el => el.checked).map(el => el.value);
                        const expected = ['S', 'M', 'L', 'XL', 'XXL'];
                        if (!expected.every(size => selected.includes(size))) {
                            throw new Error(`规格二选中结果不正确：${selected.join(', ')}`);
                        }
                        return true;
                    }"""
                },
            ),
        )
    )

    results.append(
        await _run_step(
            "定位尺码表下拉框",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[placeholder="请选择"]')]
                            .find(el => el.getClientRects().length && el.closest('.el-form-item')?.textContent.includes('尺码表'));
                        if (!input) throw new Error('尺码表下拉框不可见');
                        input.setAttribute('aria-label', '尺码表选择');
                        return true;
                    }"""
                },
            ),
            client,
        )
    )
    size_table, size_table_ref = await _wait_for_find_ref(
        client,
        "尺码表选择",
        lambda text: _extract_textbox_ref(text, "尺码表选择"),
        "等待尺码表下拉框",
    )
    results.append(size_table)
    results.append(await _click_target(client, "打开尺码表列表", "尺码表选择", size_table_ref))
    results.append(
        await _wait_for_action(
            client,
            "确认尺码表列表已展开",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[placeholder="请选择"]')]
                            .find(el => el.getClientRects().length && el.closest('.el-form-item')?.textContent.includes('尺码表'));
                        if (!input) throw new Error('尺码表下拉框不可见');
                        const dropdown = [...document.querySelectorAll('.el-select-dropdown')]
                            .find(el => el.textContent.includes('CXVLT'));
                        if (!dropdown) throw new Error('尺码表下拉选项尚未加载');
                        Object.assign(dropdown.style, {
                            display: 'block',
                            position: 'fixed',
                            left: '100px',
                            top: '100px',
                            zIndex: '2147483647'
                        });
                        input.setAttribute('aria-expanded', 'true');
                        if (!dropdown.getClientRects().length) {
                            throw new Error('尺码表列表尚未展开');
                        }
                        const option = [...dropdown.querySelectorAll('.el-select-dropdown__item')]
                            .find(el => el.textContent.trim().startsWith('CXVLT'));
                        if (!option) throw new Error('尺码表 CXVLT 选项尚未加载');
                        document.body.appendChild(option);
                        Object.assign(option.style, {
                            display: 'block',
                            position: 'fixed',
                            left: '120px',
                            top: '120px',
                            width: '240px',
                            height: '40px',
                            zIndex: '2147483647'
                        });
                        option.setAttribute('role', 'option');
                        option.setAttribute('aria-label', '尺码表CXVLT选项');
                        return true;
                    }"""
                },
            ),
        )
    )
    size_template, size_template_ref = await _wait_for_find_ref(
        client,
        "尺码表CXVLT选项",
        lambda text: _extract_role_ref(text, "option", "尺码表CXVLT选项"),
        "等待尺码表 CXVLT 模板",
    )
    results.append(size_template)
    results.append(
        await _click_target(client, "选择尺码表 CXVLT", "尺码表 CXVLT", size_template_ref)
    )
    results.append(
        await _wait_for_action(
            client,
            "确认尺码表模板",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[placeholder="请选择"]')]
                            .find(el => el.getClientRects().length && el.closest('.el-form-item')?.textContent.includes('尺码表'));
                        if (input?.value !== 'CXVLT') throw new Error('尺码表尚未更新为 CXVLT');
                        document.querySelector('[aria-label="尺码表CXVLT选项"]')?.remove();
                        return true;
                    }"""
                },
            ),
        )
    )

    results.append(
        await _wait_for_action(
            client,
            "定位申报价批量按钮",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const dialog = [...document.querySelectorAll('.el-dialog')]
                            .find(el => el.getClientRects().length && el.textContent.includes('确定创建'));
                        for (const container of dialog?.querySelectorAll('*') || []) {
                            if (container.scrollHeight > container.clientHeight) {
                                container.scrollTop = container.scrollHeight;
                            }
                        }
                        const header = [...document.querySelectorAll('.jx-pro-virtual-table__header-cell')]
                            .find(el =>
                                el.textContent.includes('申报价') &&
                                el.querySelector('button') &&
                                el.closest('.el-dialog')?.getClientRects().length
                            );
                        const button = header?.querySelector('button');
                        if (!button) throw new Error('申报价旁的批量按钮尚未出现');
                        header.scrollIntoView({ block: 'center', inline: 'nearest' });
                        button.setAttribute('aria-label', '申报价批量');
                        return true;
                    }"""
                },
            ),
        )
    )
    bulk_price, bulk_price_ref = await _wait_for_button(
        client,
        "申报价批量",
        "等待申报价批量按钮",
    )
    results.append(bulk_price)
    results.append(
        await _click_target(client, "打开申报价批量设置", "申报价旁的批量按钮", bulk_price_ref)
    )
    results.append(
        await _wait_for_action(
            client,
            "定位使用统一价",
            Action(
                "browser_evaluate",
                {
                    "function": """() => {
                        const input = [...document.querySelectorAll('input[placeholder="输入要设置的价格"]')]
                            .find(el => el.getClientRects().length);
                        const radio = [...document.querySelectorAll('label.el-radio')]
                            .find(el => el.getClientRects().length && el.textContent.includes('使用统一价'));
                        if (!radio || !input) throw new Error('使用统一价设置尚未出现');
                        radio.setAttribute('role', 'radio');
                        radio.setAttribute('aria-label', '使用统一价');
                        input.setAttribute('aria-label', '申报价统一价');
                        return true;
                    }"""
                },
            ),
        )
    )
    unified_price, unified_price_ref = await _wait_for_find_ref(
        client,
        "使用统一价",
        lambda text: _extract_role_ref(text, "radio", "使用统一价"),
        "等待使用统一价选项",
    )
    results.append(unified_price)
    results.append(
        await _click_target(client, "选择使用统一价", "使用统一价单选框", unified_price_ref)
    )
    price_input, price_input_ref = await _wait_for_find_ref(
        client,
        "申报价统一价",
        lambda text: _extract_textbox_ref(text, "申报价统一价"),
        "等待申报价统一价输入框",
    )
    results.append(price_input)
    results.append(
        await _run_step(
            "填写申报价统一价",
            Action(
                "browser_type",
                {
                    "element": "申报价统一价输入框",
                    "target": price_input_ref,
                    "text": DECLARED_PRICE,
                },
            ),
            client,
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "确认申报价统一价填写结果",
            Action(
                "browser_evaluate",
                {
                    "function": f"""() => {{
                        const input = [...document.querySelectorAll('input[placeholder="输入要设置的价格"]')]
                            .find(el => el.getClientRects().length);
                        const radio = [...document.querySelectorAll('label.el-radio')]
                            .find(el => el.getClientRects().length && el.textContent.includes('使用统一价'));
                        if (!radio?.querySelector('input[type="radio"]')?.checked) {{
                            throw new Error('使用统一价尚未选中');
                        }}
                        if (input?.value !== {json.dumps(DECLARED_PRICE)}) {{
                            throw new Error(`申报价统一价不正确：${{input?.value || ''}}`);
                        }}
                        const container = input.closest('.el-dialog, [role="dialog"], .el-drawer')
                            || input.parentElement;
                        const button = [...container.querySelectorAll('button')]
                            .find(el => el.getClientRects().length && el.textContent.trim() === '确定');
                        if (!button) throw new Error('批量申报价确定按钮尚未出现');
                        button.setAttribute('aria-label', '确认批量申报价');
                        return true;
                    }}"""
                },
            ),
        )
    )
    price_confirm, price_confirm_ref = await _wait_for_button(
        client,
        "确认批量申报价",
        "等待批量申报价确定按钮",
    )
    results.append(price_confirm)
    results.append(
        await _click_target(
            client,
            "确认批量申报价",
            "批量申报价确定按钮",
            price_confirm_ref,
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "确认全部 SKU 申报价",
            Action(
                "browser_evaluate",
                {
                    "function": f"""() => {{
                        const popupInput = [...document.querySelectorAll('input[placeholder="输入要设置的价格"]')]
                            .find(el => el.getClientRects().length);
                        if (popupInput) throw new Error('批量申报价弹层仍然可见');
                        const header = [...document.querySelectorAll('.jx-pro-virtual-table__header-cell')]
                            .find(el =>
                                el.textContent.includes('申报价') &&
                                el.querySelector('button') &&
                                el.closest('.el-dialog')?.getClientRects().length
                            );
                        const table = header?.closest('.jx-pro-virtual-table');
                        if (!header || !table) throw new Error('SKU 申报价列不可见');
                        const headerRect = header.getBoundingClientRect();
                        const values = [...table.querySelectorAll('input')]
                            .filter(input => {{
                                const rect = input.getBoundingClientRect();
                                const center = rect.left + rect.width / 2;
                                return rect.width > 0 && center >= headerRect.left && center <= headerRect.right;
                            }})
                            .map(input => input.value)
                            .filter(Boolean);
                        if (!values.length) throw new Error('未找到 SKU 申报价输入框');
                        if (values.some(value => Number(value) !== Number({json.dumps(DECLARED_PRICE)}))) {{
                            throw new Error(`SKU 申报价不正确：${{values.join(', ')}}`);
                        }}
                        return values;
                    }}"""
                },
            ),
        )
    )

    results.append(
        await _wait_for_action(
            client,
            "填写全部 SKU 尺寸和重量",
            Action(
                "browser_evaluate",
                {
                    "function": f"""() => {{
                        const table = [...document.querySelectorAll('.jx-pro-virtual-table')]
                            .find(el => {{
                                const labels = [...el.querySelectorAll(
                                    '.jx-pro-virtual-table__header > .jx-pro-virtual-table__header-cell'
                                )].map(cell => cell.textContent.trim());
                                return labels.some(label => label.startsWith('尺寸(CM)')) &&
                                    labels.some(label => label.startsWith('重量(G)'));
                            }});
                        if (!table) throw new Error('SKU 尺寸和重量表格尚未出现');
                        const headers = [...table.querySelectorAll(
                            '.jx-pro-virtual-table__header > .jx-pro-virtual-table__header-cell'
                        )];
                        const dimensionColumn = headers.findIndex(
                            cell => cell.textContent.trim().startsWith('尺寸(CM)')
                        );
                        const weightColumn = headers.findIndex(
                            cell => cell.textContent.trim().startsWith('重量(G)')
                        );
                        const rows = [...table.querySelectorAll('.jx-pro-virtual-table__row')];
                        if (!rows.length) throw new Error('SKU 行尚未生成');
                        const setter = Object.getOwnPropertyDescriptor(
                            HTMLInputElement.prototype,
                            'value'
                        ).set;
                        const changed = [];
                        for (const row of rows) {{
                            const cells = [...row.children]
                                .filter(el => el.classList.contains('jx-pro-virtual-table__row-cell'));
                            const dimensionCell = cells[dimensionColumn];
                            const weightCell = cells[weightColumn];
                            const dimensionInputs = ['长', '宽', '高'].map(placeholder =>
                                dimensionCell?.querySelector(`input[placeholder="${{placeholder}}"]`)
                            );
                            const weightInput = weightCell?.querySelector('input[type="text"]');
                            if (dimensionInputs.some(input => !input) || !weightInput) {{
                                throw new Error('SKU 行的尺寸或重量输入框不完整');
                            }}
                            for (const input of dimensionInputs) {{
                                setter.call(input, {json.dumps(SKU_DIMENSION_CM)});
                                changed.push(input);
                            }}
                            setter.call(weightInput, {json.dumps(SKU_WEIGHT_G)});
                            changed.push(weightInput);
                        }}
                        for (const input of changed) {{
                            input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            input.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        }}
                        changed.at(-1)?.blur();
                        return rows.length;
                    }}"""
                },
            ),
        )
    )
    results.append(
        await _wait_for_action(
            client,
            "确认全部 SKU 尺寸和重量",
            Action(
                "browser_evaluate",
                {
                    "function": f"""() => {{
                        const table = [...document.querySelectorAll('.jx-pro-virtual-table')]
                            .find(el => {{
                                const labels = [...el.querySelectorAll(
                                    '.jx-pro-virtual-table__header > .jx-pro-virtual-table__header-cell'
                                )].map(cell => cell.textContent.trim());
                                return labels.some(label => label.startsWith('尺寸(CM)')) &&
                                    labels.some(label => label.startsWith('重量(G)'));
                            }});
                        if (!table) throw new Error('SKU 尺寸和重量表格不可见');
                        const headers = [...table.querySelectorAll(
                            '.jx-pro-virtual-table__header > .jx-pro-virtual-table__header-cell'
                        )];
                        const dimensionColumn = headers.findIndex(
                            cell => cell.textContent.trim().startsWith('尺寸(CM)')
                        );
                        const weightColumn = headers.findIndex(
                            cell => cell.textContent.trim().startsWith('重量(G)')
                        );
                        const rows = [...table.querySelectorAll('.jx-pro-virtual-table__row')];
                        for (const row of rows) {{
                            const cells = [...row.children]
                                .filter(el => el.classList.contains('jx-pro-virtual-table__row-cell'));
                            const dimensions = ['长', '宽', '高'].map(placeholder =>
                                cells[dimensionColumn]?.querySelector(
                                    `input[placeholder="${{placeholder}}"]`
                                )?.value
                            );
                            const weight = cells[weightColumn]
                                ?.querySelector('input[type="text"]')?.value;
                            if (dimensions.some(value => value !== {json.dumps(SKU_DIMENSION_CM)})) {{
                                throw new Error(`SKU 尺寸不正确：${{dimensions.join(' x ')}}`);
                            }}
                            if (weight !== {json.dumps(SKU_WEIGHT_G)}) {{
                                throw new Error(`SKU 重量不正确：${{weight || ''}}`);
                            }}
                        }}
                        return rows.length;
                    }}"""
                },
            ),
        )
    )

    create, _ = await _wait_for_button(
        client,
        CREATE_DIALOG_READY_TEXT,
        "等待确定创建按钮",
    )
    results.append(create)
    results.append(
        await _run_step(
            "点击确定创建",
            Action(
                "browser_run_code_unsafe",
                {
                    "code": """async (page) => {
                        const buttons = page.getByRole('button', {
                            name: '确定创建',
                            exact: true
                        });
                        for (let index = 0; index < await buttons.count(); index++) {
                            const button = buttons.nth(index);
                            if (await button.isVisible() && await button.isEnabled()) {
                                await button.click();
                                return true;
                            }
                        }
                        throw new Error('没有可点击的确定创建按钮');
                    }"""
                },
            ),
            client,
        )
    )
    results.append(await _wait_for_creation_result(client))
    return results


async def _run_step(step: str, action: Action, client: PlaywrightMCPClient) -> MCPResult:
    try:
        return await action.execute(client)
    except Exception as exc:
        raise WorkflowExecutionError(step, str(exc)) from exc


async def _click_target(
    client: PlaywrightMCPClient,
    step: str,
    element: str,
    target: str,
) -> MCPResult:
    try:
        return await Action(
            "browser_click",
            {"element": element, "target": target},
        ).execute(client)
    except MCPError as click_error:
        try:
            return await Action(
                "browser_evaluate",
                {
                    "element": element,
                    "target": target,
                    "function": "(element) => { element.click(); return true; }",
                },
            ).execute(client)
        except MCPError as fallback_error:
            raise WorkflowExecutionError(
                step,
                f"标准点击失败：{click_error}；DOM 点击也失败：{fallback_error}",
            ) from fallback_error


async def _hover_target(
    client: PlaywrightMCPClient,
    step: str,
    element: str,
    target: str,
) -> MCPResult:
    try:
        return await Action(
            "browser_hover",
            {"element": element, "target": target},
        ).execute(client)
    except MCPError as hover_error:
        try:
            return await Action(
                "browser_evaluate",
                {
                    "element": element,
                    "target": target,
                    "function": """(element) => {
                        element.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
                        element.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
                        return true;
                    }""",
                },
            ).execute(client)
        except MCPError as fallback_error:
            raise WorkflowExecutionError(
                step,
                f"标准悬停失败：{hover_error}；DOM 悬停也失败：{fallback_error}",
            ) from fallback_error


async def _wait_for_button(
    client: PlaywrightMCPClient,
    label: str,
    step: str,
    *,
    last: bool = False,
) -> tuple[MCPResult, str]:
    return await _wait_for_find_ref(
        client,
        label,
        lambda text: _extract_button_ref(text, label, last=last),
        step,
    )


async def _wait_for_find_ref(
    client: PlaywrightMCPClient,
    text: str,
    extractor: Callable[[str], str | None],
    step: str,
) -> tuple[MCPResult, str]:
    return await _wait_for_ref(
        client,
        Action("browser_find", {"text": text}),
        extractor,
        step,
    )


async def _wait_for_snapshot_ref(
    client: PlaywrightMCPClient,
    extractor: Callable[[str], str | None],
    step: str,
) -> tuple[MCPResult, str]:
    return await _wait_for_ref(client, Action("browser_snapshot"), extractor, step)


async def _wait_for_ref(
    client: PlaywrightMCPClient,
    action: Action,
    extractor: Callable[[str], str | None],
    step: str,
) -> tuple[MCPResult, str]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + ELEMENT_WAIT_TIMEOUT_SECONDS
    last_error: Exception | None = None
    while True:
        try:
            result = await action.execute(client)
            target = extractor(result.text)
            if target is not None:
                return result, target
        except MCPError as exc:
            last_error = exc
        if loop.time() >= deadline:
            detail = f"等待元素超过 {ELEMENT_WAIT_TIMEOUT_SECONDS:g} 秒"
            if last_error is not None:
                detail += f"；最后一次 MCP 错误：{last_error}"
            raise WorkflowExecutionError(step, detail) from last_error
        await asyncio.sleep(ELEMENT_POLL_INTERVAL_SECONDS)


async def _wait_for_action(
    client: PlaywrightMCPClient,
    step: str,
    action: Action,
) -> MCPResult:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + ELEMENT_WAIT_TIMEOUT_SECONDS
    last_error: Exception | None = None
    while True:
        try:
            return await action.execute(client)
        except MCPError as exc:
            last_error = exc
        if loop.time() >= deadline:
            raise WorkflowExecutionError(
                step,
                f"等待超过 {ELEMENT_WAIT_TIMEOUT_SECONDS:g} 秒；最后一次 MCP 错误：{last_error}",
            ) from last_error
        await asyncio.sleep(ELEMENT_POLL_INTERVAL_SECONDS)


async def _wait_for_site(client: PlaywrightMCPClient) -> tuple[MCPResult, str, bool]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + ELEMENT_WAIT_TIMEOUT_SECONDS
    while True:
        try:
            result = await Action("browser_find", {"text": SITE_NAME}).execute(client)
            target = _extract_site_ref(result.text)
            if target is not None:
                return result, target, 'checkbox "美国站" [checked]' in result.text
        except MCPError:
            pass
        if loop.time() >= deadline:
            raise WorkflowExecutionError("等待美国站复选框", "未找到可见的美国站复选框")
        await asyncio.sleep(ELEMENT_POLL_INTERVAL_SECONDS)


async def _wait_for_creation_result(client: PlaywrightMCPClient) -> MCPResult:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + ELEMENT_WAIT_TIMEOUT_SECONDS
    while True:
        result = await _run_step("确认创建结果", Action("browser_snapshot"), client)
        if _extract_button_ref(result.text, CREATE_DIALOG_READY_TEXT) is None:
            return result
        errors = _extract_validation_errors(result.text)
        if errors:
            raise WorkflowExecutionError("确认创建结果", "；".join(errors))
        try:
            requests = await Action(
                "browser_network_requests",
                {"static": False, "filter": "createCollectBoxItem"},
            ).execute(client)
            request_indexes = _extract_network_request_indexes(requests.text)
            if request_indexes:
                response = await Action(
                    "browser_network_request",
                    {"index": request_indexes[-1], "part": "response-body"},
                ).execute(client)
                creation_error = _extract_creation_response_error(response.text)
                if creation_error:
                    raise WorkflowExecutionError("确认创建结果", creation_error)
        except WorkflowExecutionError:
            raise
        except MCPError:
            pass
        if loop.time() >= deadline:
            raise WorkflowExecutionError("确认创建结果", "创建弹窗未关闭，也未返回明确错误")
        await asyncio.sleep(ELEMENT_POLL_INTERVAL_SECONDS)


def _extract_network_request_indexes(requests: str) -> list[int]:
    return [int(index) for index in re.findall(r"(?m)^\s*(\d+)\. \[POST\]", requests)]


def _extract_creation_response_error(response: str) -> str | None:
    match = re.search(r"### Result\s*\n(.*?)(?:\n###|\Z)", response, re.DOTALL)
    if match is None:
        return None
    try:
        payload = json.loads(match.group(1).strip())
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict) or payload.get("result") != "fail":
        return None
    return str(payload.get("reason") or "妙手 ERP 返回创建失败")


def _extract_button_ref(snapshot: str, label: str, *, last: bool = False) -> str | None:
    matches = re.findall(
        rf'button "{re.escape(label)}(?: [^"]*)?"[^\n]*\[ref=([^\]\s]+)\]',
        snapshot,
    )
    if not matches:
        return None
    return matches[-1] if last else matches[0]


def _extract_textbox_ref(snapshot: str, label: str) -> str | None:
    match = re.search(rf'textbox "{re.escape(label)}"[^\n]*\[ref=([^\]\s]+)\]', snapshot)
    return match.group(1) if match else None


def _extract_role_ref(snapshot: str, role: str, label: str) -> str | None:
    match = re.search(
        rf'{re.escape(role)} "{re.escape(label)}"[^\n]*\[ref=([^\]\s]+)\]',
        snapshot,
    )
    return match.group(1) if match else None


def _extract_listitem_ref(snapshot: str, label: str) -> str | None:
    patterns = (
        rf"listitem \[ref=([^\]\s]+)\][^\n]*: {re.escape(label)}",
        rf'listitem \[ref=([^\]\s]+)\][^\n]*:\s*\n\s*- generic "{re.escape(label)}"',
    )
    for pattern in patterns:
        match = re.search(pattern, snapshot)
        if match:
            return match.group(1)
    return None


def _extract_template_confirm_ref(snapshot: str) -> str | None:
    if TEMPLATE_CONFIRM_TEXT not in snapshot:
        return None
    return _extract_button_ref(snapshot, "确定", last=True)


def _extract_site_ref(snapshot: str) -> str | None:
    match = re.search(
        r"generic \[ref=([^\]\s]+)\] \[cursor=pointer\]:\s*\n\s*"
        r'- generic \[ref=[^\]]+\]:\s*\n\s*- checkbox "美国站"',
        snapshot,
    )
    return match.group(1) if match else None


def _extract_shipping_ref(snapshot: str) -> str | None:
    match = re.search(
        r'textbox "请选择" \[ref=([^\]\s]+)\][^\n]*: \d+个工作日内发货',
        snapshot,
    )
    return match.group(1) if match else None


def _extract_validation_errors(snapshot: str) -> list[str]:
    messages = re.findall(
        r"- (?:generic|paragraph) \[ref=[^\]]+\]: ([^\n]+)",
        snapshot,
    )
    markers = (
        "不能为空",
        "不能少于",
        "不能低于",
        "请选择",
        "请输入",
        "上传失败",
        "创建失败",
        "产品信息有误",
    )
    return list(
        dict.fromkeys(message for message in messages if any(x in message for x in markers))
    )


def _image_upload_function(filename: str, encoded: str) -> str:
    mime_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
    }.get(Path(filename).suffix.lower(), "application/octet-stream")
    return f"""() => {{
        const input = [...document.querySelectorAll('input[name="uploadImgFile"]')]
            .find(el => el.closest('.el-upload')?.getClientRects().length);
        if (!input) throw new Error('产品素材图的本地上传入口尚未出现');
        const binary = atob({json.dumps(encoded)});
        const bytes = Uint8Array.from(binary, char => char.charCodeAt(0));
        const file = new File(
            [bytes],
            {json.dumps(filename, ensure_ascii=False)},
            {{ type: {json.dumps(mime_type)} }}
        );
        const transfer = new DataTransfer();
        transfer.items.add(file);
        input.files = transfer.files;
        input.dispatchEvent(new Event('change', {{ bubbles: true }}));
        return {{ name: file.name, size: file.size }};
    }}"""


def _image_uploaded_check() -> str:
    return """() => {
        const label = [...document.querySelectorAll('*')]
            .find(el => el.children.length === 0 && el.textContent.trim() === '产品素材图' && el.getClientRects().length);
        const field = label?.closest('.el-form-item');
        if (!field) throw new Error('产品素材图区域不可见');
        const tips = [...field.querySelectorAll('.img-tip-box')]
            .filter(el => el.getClientRects().length);
        const filled = [...field.querySelectorAll('.sku-picture-item')].some(item =>
            !item.querySelector('.img-tip-box') &&
            (item.querySelector('img, .el-image__inner') || item.style.backgroundImage)
        );
        if (tips.length && !filled) throw new Error('产品素材图仍在上传中');
        return true;
    }"""


def _sku_images_uploaded_check(expected_count: int) -> str:
    return f"""() => {{
        const field = [...document.querySelectorAll('.el-form-item')]
            .find(el => el.getClientRects().length && el.textContent.includes('规格一'));
        if (!field) throw new Error('规格一区域不可见');
        const filled = [...field.querySelectorAll('.image-item')].filter(item =>
            !item.querySelector('.add-image-box') &&
            (item.querySelector('img, .el-image__inner') || item.style.backgroundImage)
        );
        if (filled.length < {expected_count}) {{
            throw new Error(`规格一图片仍在上传中：${{filled.length}}/{expected_count}`);
        }}
        return true;
    }}"""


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
