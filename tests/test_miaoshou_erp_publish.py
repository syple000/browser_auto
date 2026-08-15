import asyncio
from collections import defaultdict
from types import SimpleNamespace

import pytest

import workflows.miaoshou_erp_publish as workflow
from workflows.miaoshou_erp_publish import WorkflowExecutionError
from wrappers.mcp import PlaywrightMCPClient


class FakeMCPClient:
    def __init__(self, *, ready_after: int = 0, fail_click: bool = False) -> None:
        self.calls = []
        self.ready_after = ready_after
        self.fail_click = fail_click
        self.find_attempts = defaultdict(int)

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        is_error = self.fail_click and name == "browser_click"
        text = name
        if name == "browser_find":
            label = arguments["text"]
            self.find_attempts[label] += 1
            if self.find_attempts[label] <= self.ready_after:
                text = f'No matches found for "{label}"'
            else:
                text = f'- button "{label}" [ref=button-ref]'
        if is_error:
            text = "element is not stable"
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            structured_content=None,
            is_error=is_error,
        )


def make_client(tmp_path, transport: FakeMCPClient) -> PlaywrightMCPClient:
    client = PlaywrightMCPClient(workspace=tmp_path)
    client._client = transport
    return client


def test_wait_for_button_polls_until_ref_exists(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(workflow, "ELEMENT_POLL_INTERVAL_SECONDS", 0)
    transport = FakeMCPClient(ready_after=2)

    _, target = asyncio.run(
        workflow._wait_for_button(make_client(tmp_path, transport), "创建产品", "等待按钮")
    )

    assert target == "button-ref"
    assert transport.find_attempts["创建产品"] == 3


def test_wait_for_button_reports_named_timeout(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(workflow, "ELEMENT_WAIT_TIMEOUT_SECONDS", 0)
    transport = FakeMCPClient(ready_after=999)

    with pytest.raises(WorkflowExecutionError, match="等待创建产品按钮") as captured:
        asyncio.run(
            workflow._wait_for_button(
                make_client(tmp_path, transport),
                "创建产品",
                "等待创建产品按钮",
            )
        )

    assert "等待元素超过 0 秒" in str(captured.value)


def test_click_falls_back_to_dom_click(tmp_path) -> None:
    transport = FakeMCPClient(fail_click=True)

    asyncio.run(
        workflow._click_target(
            make_client(tmp_path, transport),
            "点击创建产品",
            "创建产品按钮",
            "button-ref",
        )
    )

    assert transport.calls == [
        ("browser_click", {"element": "创建产品按钮", "target": "button-ref"}),
        (
            "browser_evaluate",
            {
                "element": "创建产品按钮",
                "target": "button-ref",
                "function": "(element) => { element.click(); return true; }",
            },
        ),
    ]


def test_extracts_refs_from_real_snapshot_shapes() -> None:
    snapshot = """
    - button "引用模板 " [ref=template-ref] [cursor=pointer]
    - listitem [ref=template-item] [cursor=pointer]:
      - generic "CXVLT" [ref=template-label]
    - listitem [ref=shipping-item] [cursor=pointer]: 2个工作日内发货
    """

    assert workflow._extract_button_ref(snapshot, "引用模板") == "template-ref"
    assert workflow._extract_listitem_ref(snapshot, "CXVLT") == "template-item"
    assert workflow._extract_listitem_ref(snapshot, "2个工作日内发货") == "shipping-item"


def test_template_confirmation_uses_innermost_confirm_button() -> None:
    snapshot = """
    - button "确定" [ref=background-confirm]
    - dialog "提示":
      - paragraph: 您确定引用此模板?
      - button "确定" [ref=dialog-confirm]
    """

    assert workflow._extract_template_confirm_ref(snapshot) == "dialog-confirm"


def test_upload_script_targets_product_image_input() -> None:
    script = workflow._image_upload_function("测试.jpg", "YWJj")

    assert 'input[name="uploadImgFile"]' in script
    assert "new File(" in script
    assert '"测试.jpg"' in script
    assert "input.dispatchEvent(new Event('change'" in script


def test_upload_script_uses_file_mime_type() -> None:
    assert 'type: "image/png"' in workflow._image_upload_function("测试.png", "YWJj")
    assert 'type: "image/jpeg"' in workflow._image_upload_function("测试.jpg", "YWJj")


def test_three_sku_images_are_configured() -> None:
    assert len(workflow.SKU_IMAGE_PATHS) == 3
    assert all(path.name for path in workflow.SKU_IMAGE_PATHS)


def test_sku_image_check_waits_for_expected_count() -> None:
    script = workflow._sku_images_uploaded_check(3)

    assert "filled.length < 3" in script
    assert "${filled.length}/3" in script


def test_main_sku_is_configured() -> None:
    assert workflow.MAIN_SKU == "CXVLT0878"


def test_color_matches_uploaded_product_images() -> None:
    assert workflow.COLOR_NAME == "白色"


def test_extracts_create_request_indexes() -> None:
    requests = """
    12. [GET] https://example.test/list => [200] OK
    527. [POST] https://example.test/createCollectBoxItem => [200] OK
    """

    assert workflow._extract_network_request_indexes(requests) == [527]


def test_extracts_creation_business_error() -> None:
    response = """### Result
    {"result":"fail","reason":"销售属性【颜色】，存在name为空"}
    """

    assert workflow._extract_creation_response_error(response) == "销售属性【颜色】，存在name为空"
    assert workflow._extract_creation_response_error('### Result\n{"result":"success"}') is None


def test_extracts_field_and_alert_validation_errors() -> None:
    snapshot = """
    - generic [ref=field-error]: 图片数量不能低于3张
    - alert [ref=alert]:
      - paragraph [ref=alert-text]: 产品信息有误，请检查
    """

    assert workflow._extract_validation_errors(snapshot) == [
        "图片数量不能低于3张",
        "产品信息有误，请检查",
    ]


def test_missing_image_is_reported_before_mcp_calls(tmp_path) -> None:
    transport = FakeMCPClient()
    missing = tmp_path / "missing.jpg"

    with pytest.raises(WorkflowExecutionError, match="读取产品素材图"):
        asyncio.run(workflow.execute(make_client(tmp_path, transport), missing))

    assert transport.calls == []
