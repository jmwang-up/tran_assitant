# 翻译助手交互改进 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现用户提出的 8 项交互改进——粘贴即翻译、语法讲解开关（默认关）、窗口内配置大模型 API、字号可调、超时可配、追问支持中文输入。

**Architecture:** 配置从 `QSettings` 读取并经设置对话框编辑；语法讲解开关控制协调器是否在翻译后自动触发解析；窗口事件过滤器拦截粘贴触发翻译；字号经全局样式表统一应用；追问输入框改用多行 `QTextEdit`。业务层 `ModelClient`/`AnalysisService` 接口不变，仅新增 `set_client` 支持运行时换客户端。

**Tech Stack:** Python 3.12、PySide6、pytest、pytest-qt；配置用 `QSettings`。

**Spec:** [docs/superpowers/specs/2026-11-22-translation-assistant-ux-fixes-design.md](docs/superpowers/specs/2026-11-22-translation-assistant-ux-fixes-design.md)

## Global Constraints

- Python 3.12+，PySide6，pytest + pytest-qt；测试用 `QT_QPA_PLATFORM=offscreen`。
- TDD：每个任务先写失败测试，看它因目标行为缺失而失败，再实现，复跑通过。
- 不在代码或测试中写入真实密钥；测试用 `test-key` 等占位值。
- 外部文本一律按纯文本展示（`Qt.PlainText`）。
- 不自动重试；超时等失败由用户手动点"重试"。
- 取消环境变量配置方式；配置改由 `QSettings` + 设置对话框。
- 语法讲解开关默认关闭；未配置 API 时开关不可用。
- 每次提交用任务快照；旧任务/旧尝试响应不得覆盖当前状态（既有约束，不破坏）。

## Review Focus

以下为设计隐含但各任务测试未必直接覆盖、最可能影响真实使用者的输入/失败模式，已在对应任务补测试：

1. **粘贴空白文本**：粘贴只含空白时不应触发翻译、不发请求——Task 8 测试。
2. **翻译完成后再开启语法开关**：不应对已就绪的译文追溯触发解析，仅新提交生效——Task 4 测试。
3. **设置对话框保存空必填项**：保存时校验，空 `base_url`/`model`/`api_key` 不落盘——Task 2 测试。
4. **字号重启后保留**：从 `QSettings` 恢复上次选择——Task 9 测试。
5. **追问多行中文输入**：`QTextEdit` 接受中文与换行并提交——Task 10 测试。

---

## 文件结构

- 新增：`src/translation_assistant/ui/settings_dialog.py`、`tests/test_settings_dialog.py`
- 修改：`src/translation_assistant/settings.py`、`src/translation_assistant/analysis_service.py`、`src/translation_assistant/__main__.py`、`src/translation_assistant/ui/task_runner.py`、`src/translation_assistant/ui/main_window.py`、`src/translation_assistant/ui/result_view.py`、`src/translation_assistant/model_client.py`
- 测试：`tests/test_settings.py`、`tests/test_analysis_service.py`、`tests/test_task_runner.py`、`tests/test_window.py`、`tests/test_model_client.py`、`tests/test_follow_up.py`

---

### Task 1: Settings 经 QSettings 持久化（load/save + timeout）

**Files:**
- Modify: `src/translation_assistant/settings.py`
- Test: `tests/test_settings.py`

**Interfaces:**
- Produces: `Settings.load(qsettings: QSettings) -> Settings`、`Settings.save(qsettings: QSettings) -> None`。`Settings` 已有字段 `base_url`/`model`/`api_key`/`timeout`。

- [ ] **Step 1: 写失败测试**

在 `tests/test_settings.py` 追加：

```python
def test_load_from_qsettings():
    from PySide6.QtCore import QSettings
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    qs.setValue("base_url", "https://api.example.com/v1")
    qs.setValue("model", "test-model")
    qs.setValue("api_key", "test-key")
    qs.setValue("timeout", 60)
    settings = Settings.load(qs)
    assert settings.base_url == "https://api.example.com/v1"
    assert settings.model == "test-model"
    assert settings.api_key == "test-key"
    assert settings.timeout == 60.0


def test_save_to_qsettings():
    from PySide6.QtCore import QSettings
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    Settings("https://api.example.com/v1", "test-model", "test-key", 45.0).save(qs)
    assert qs.value("base_url") == "https://api.example.com/v1"
    assert qs.value("model") == "test-model"
    assert qs.value("api_key") == "test-key"
    assert float(qs.value("timeout")) == 45.0
```

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_settings.py -q`
Expected: FAIL，`AttributeError: type object 'Settings' has no attribute 'load'`（或 `save`）。

- [ ] **Step 3: 实现 `Settings.load` / `Settings.save`**

在 `settings.py` 的 `Settings` 类上加两个静态/类方法。键名用 `base_url`/`model`/`api_key`/`timeout`。`load` 读取四个键，`timeout` 缺失或非法时用 `DEFAULT_TIMEOUT`。`save` 写入四个键。保留既有 `from_env` 与 `validate` 不变。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_settings.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/settings.py tests/test_settings.py
git commit -m "feat: add Settings QSettings load/save"
```

### Task 2: 设置对话框

**Files:**
- Create: `src/translation_assistant/ui/settings_dialog.py`
- Test: `tests/test_settings_dialog.py`

**Interfaces:**
- Consumes: `Settings`、`Settings.load`/`Settings.save`（Task 1）。
- Produces: `SettingsDialog(qsettings: QSettings, parent: QWidget | None = None)`，含属性 `base_url_edit`、`model_edit`、`api_key_edit`、`timeout_edit`（均为 `QLineEdit`）。点"保存"时校验必填项、写回 `qsettings` 并关闭；点"取消"不写。

- [ ] **Step 1: 写失败测试**

新建 `tests/test_settings_dialog.py`：

```python
from PySide6.QtCore import QSettings
from translation_assistant.settings import Settings
from translation_assistant.ui.settings_dialog import SettingsDialog


def test_dialog_saves_valid_config(qtbot):
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    dialog = SettingsDialog(qs)
    qtbot.addWidget(dialog)
    dialog.base_url_edit.setText("https://api.example.com/v1")
    dialog.model_edit.setText("test-model")
    dialog.api_key_edit.setText("test-key")
    dialog.timeout_edit.setText("60")
    dialog.save_button.click()
    loaded = Settings.load(qs)
    assert loaded.base_url == "https://api.example.com/v1"
    assert loaded.timeout == 60.0


def test_dialog_rejects_empty_required_fields(qtbot):
    qs = QSettings("translation-assistant", "test")
    qs.clear()
    dialog = SettingsDialog(qs)
    qtbot.addWidget(dialog)
    dialog.base_url_edit.setText("")
    dialog.model_edit.setText("test-model")
    dialog.api_key_edit.setText("test-key")
    dialog.save_button.click()
    # 不应落盘，且对话框不关闭（仍可见）
    assert Settings.load(qs).base_url == ""
    assert dialog.isVisible() or dialog.isVisibleTo(dialog.parent()) or not dialog.done
```

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_settings_dialog.py -q`
Expected: FAIL，`ModuleNotFoundError: No module named 'translation_assistant.ui.settings_dialog'`。

- [ ] **Step 3: 实现 `SettingsDialog`**

在 `settings_dialog.py` 实现 `SettingsDialog(QDialog)`：构造时从 `qsettings` 用 `Settings.load` 填充四个 `QLineEdit`；"保存"按钮校验 `base_url`/`model`/`api_key` 非空、`timeout` 为正数，不合规则不关闭并提示（`QMessageBox.warning`），合规则 `Settings.save` 写回并 `accept()`；"取消"按钮 `reject()`。暴露 `save_button` 属性。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_settings_dialog.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/ui/settings_dialog.py tests/test_settings_dialog.py
git commit -m "feat: add settings dialog with validation"
```

### Task 3: 配置管线——AnalysisService.set_client + 客户端构建

**Files:**
- Modify: `src/translation_assistant/analysis_service.py`、`src/translation_assistant/__main__.py`
- Test: `tests/test_analysis_service.py`

**Interfaces:**
- Consumes: `ModelClient`、`Settings`（Task 1）。
- Produces: `AnalysisService.set_client(client: ModelClient) -> None`；`__main__.load_settings(qsettings: QSettings) -> Settings`；`__main__.build_client(settings: Settings) -> tuple[ModelClient, bool]`（返回 `(client, config_complete)`，配置不完整时 client 为未配置占位、`config_complete=False`）。

- [ ] **Step 1: 写失败测试**

在 `tests/test_analysis_service.py` 追加：

```python
def test_service_set_client_swaps_client():
    from tests.fakes import RecordingClient
    from translation_assistant.analysis_service import AnalysisService
    first = RecordingClient(["a"])
    second = RecordingClient(["b"])
    service = AnalysisService(first)
    service.set_client(second)
    result = service.translate("task-1", "One.")  # 会调用 second
    assert second.requests  # 用的是新客户端
    assert not first.requests
```

在 `tests/test_settings.py`（或新建 `tests/test_main_config.py`）追加：

```python
def test_build_client_complete_and_incomplete():
    from translation_assistant.__main__ import build_client
    from translation_assistant.settings import Settings
    client, complete = build_client(Settings("https://api.example.com/v1", "m", "k", 30.0))
    assert complete is True
    assert type(client).__name__ == "HttpModelClient"
    client2, complete2 = build_client(Settings("", "m", "k", 30.0))
    assert complete2 is False
```

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_analysis_service.py tests/test_settings.py -q`
Expected: FAIL，`AnalysisService` 无 `set_client`、`__main__` 无 `build_client`。

- [ ] **Step 3: 实现 `set_client` 与 `build_client`/`load_settings`**

`analysis_service.py`：在 `AnalysisService` 加 `set_client(client)`，替换 `self._client`。

`__main__.py`：保留 `_NotConfiguredClient` 与 `_make_client`（暂不删，Task 6 重写 `main()` 时移除）；加 `load_settings(qsettings: QSettings) -> Settings`（用 `Settings.load`）；加 `build_client(settings: Settings) -> tuple[ModelClient, bool]`：`settings.validate()` 通过则返回 `(HttpModelClient(settings.base_url, settings.model, settings.api_key, timeout=settings.timeout), True)`，否则返回 `(_NotConfiguredClient(), False)`。本任务不改动 `main()`。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_analysis_service.py tests/test_settings.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/analysis_service.py src/translation_assistant/__main__.py tests/test_analysis_service.py tests/test_settings.py
git commit -m "feat: add set_client and config-based client building"
```

### Task 4: 协调器语法讲解门控

**Files:**
- Modify: `src/translation_assistant/ui/task_runner.py`
- Test: `tests/test_task_runner.py`

**Interfaces:**
- Produces: `TaskCoordinator.set_grammar_enabled(enabled: bool) -> None`。翻译成功时，若 `enabled` 为 False 则不自动触发解析、直接进入 `ready`；为 True 则照常触发解析。

- [ ] **Step 1: 写失败测试**

在 `tests/test_task_runner.py` 追加：

```python
def test_grammar_disabled_skips_analysis(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    coordinator.set_grammar_enabled(False)
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert coordinator.snapshot.analysis is None
    assert len(client.calls) == 1  # 只调用了翻译，未调用解析


def test_grammar_enabled_runs_analysis(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    client.queue(_analysis_json())
    coordinator.set_grammar_enabled(True)
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "analyzing")
    qtbot.waitUntil(lambda: client.inflight >= 2)
    client.release(1)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert coordinator.snapshot.analysis is not None


def test_grammar_toggle_after_ready_does_not_retroactively_analyze(qtbot, coordinator, client):
    client.queue(_translation_json("One.", "一。"))
    coordinator.set_grammar_enabled(False)
    coordinator.submit("One.")
    qtbot.waitUntil(lambda: client.inflight >= 1)
    client.release(0)
    qtbot.waitUntil(lambda: coordinator.snapshot.phase == "ready")
    assert len(client.calls) == 1
    coordinator.set_grammar_enabled(True)  # 翻译已完成，不应追溯触发解析
    qtbot.wait(100)
    assert len(client.calls) == 1
    assert coordinator.snapshot.analysis is None
```

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_task_runner.py -q`
Expected: FAIL，`TaskCoordinator` 无 `set_grammar_enabled`；且默认应视为禁用（翻译后不解析）。

- [ ] **Step 3: 实现门控**

在 `TaskCoordinator.__init__` 加 `self._grammar_enabled = False`（默认关闭）。加 `set_grammar_enabled(enabled)`。在 `_handle_stage_result` 的翻译分支：若 `self._grammar_enabled` 为 False，则设 `phase="ready"`、不生成 analysis_token、不 `_spawn`，直接 `_emit_snapshot`；为 True 则照常。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_task_runner.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/ui/task_runner.py tests/test_task_runner.py
git commit -m "feat: gate auto-analysis behind grammar toggle"
```

### Task 5: 窗口语法开关 + 配置就绪状态 + 结果视图提示

**Files:**
- Modify: `src/translation_assistant/ui/main_window.py`、`src/translation_assistant/ui/result_view.py`
- Test: `tests/test_window.py`

**Interfaces:**
- Consumes: `TaskCoordinator.set_grammar_enabled`（Task 4）。
- Produces: `MainWindow.grammar_checkbox`（`QCheckBox`，默认不勾选）、`MainWindow.set_config_complete(complete: bool) -> None`、`MainWindow.settings_button`、`MainWindow.settings_requested = Signal()`；`ResultView.set_grammar_enabled(enabled: bool) -> None`，关闭时语法区显示"语法讲解已关闭"提示。

- [ ] **Step 1: 写失败测试**

在 `tests/test_window.py` 追加：

```python
def test_grammar_checkbox_default_off(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert not window.grammar_checkbox.isChecked()


def test_config_incomplete_disables_grammar_toggle(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.set_config_complete(False)
    assert not window.grammar_checkbox.isEnabled()
    window.set_config_complete(True)
    assert window.grammar_checkbox.isEnabled()


def test_grammar_toggle_forwards_to_coordinator(qtbot):
    window = MainWindow()
    coordinator = TaskCoordinator(AnalysisService(RecordingClient([])))
    window.attach_coordinator(coordinator)
    window.set_config_complete(True)
    window.grammar_checkbox.setChecked(True)
    assert coordinator._grammar_enabled is True
```

在 `tests/test_follow_up.py` 或 `tests/test_window.py` 追加：

```python
def test_result_view_grammar_off_hint(qtbot):
    view = ResultView()
    qtbot.addWidget(view)
    view.set_grammar_enabled(False)
    snapshot = _ready_snapshot_without_analysis()  # 仅译文、无解析
    view.render(snapshot)
    assert "已关闭" in view._grammar_container.layout().itemAt(0).widget().text()
```

（`_ready_snapshot_without_analysis` 用 `TaskSnapshot(phase="ready", translation=..., analysis=None)` 构造，复用既有夹具。）

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_window.py -q`
Expected: FAIL，`MainWindow` 无 `grammar_checkbox`/`set_config_complete`，`ResultView` 无 `set_grammar_enabled`。

- [ ] **Step 3: 实现窗口与结果视图**

`main_window.py`：`MainWindow.__init__` 增加 `qsettings: QSettings | None = None` 参数，默认新建 `QSettings("translation-assistant", "settings")` 并保存为 `self._qsettings`。在工具栏加"设置"按钮（`settings_button`，发 `settings_requested`）与"语法讲解"复选框（`grammar_checkbox`，默认不勾选）。`_build_ui` 末尾从 `self._qsettings` 读 `grammar_enabled` 设置复选框初值。`set_config_complete(complete)`：设置复选框可用性；`False` 时取消勾选并同步关闭。复选框 `stateChanged` 连接 `_on_grammar_toggled`：调用 `self._coordinator.set_grammar_enabled(checked)` 与 `self.result_view.set_grammar_enabled(checked)`，并把状态写入 `self._qsettings`。`attach_coordinator` 末尾调用一次 `_on_grammar_toggled` 以应用初始状态。

`result_view.py`：加 `self._grammar_enabled = False` 与 `set_grammar_enabled(enabled)`。在 `render` 中，当有译文但 `analysis is None` 时：若 `_grammar_enabled` 为 False，语法区显示"语法讲解已关闭，可在工具栏开启"；否则显示"解析尚未完成，可重试解析"。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_window.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/ui/main_window.py src/translation_assistant/ui/result_view.py tests/test_window.py tests/test_follow_up.py
git commit -m "feat: add grammar toggle, config-ready state, grammar-off hint"
```

### Task 6: __main__ 装配 + 设置流程接线

**Files:**
- Modify: `src/translation_assistant/__main__.py`

**Interfaces:**
- Consumes: `load_settings`/`build_client`（Task 3）、`SettingsDialog`（Task 2）、`MainWindow.settings_requested`/`set_config_complete`（Task 5）、`AnalysisService.set_client`（Task 3）。

- [ ] **Step 1: 重写 `main()` 装配**

`main()`：`qsettings = QSettings("translation-assistant", "settings")`；`settings = load_settings(qsettings)`；`client, complete = build_client(settings)`；`service = AnalysisService(client)`；`coordinator = TaskCoordinator(service)`；`window = MainWindow()`；`window.attach_coordinator(coordinator)`；`window.set_config_complete(complete)`；连接 `window.settings_requested` 到 `_open_settings`：打开 `SettingsDialog(qsettings)`，若接受则 `settings = load_settings(qsettings)`、`client, complete = build_client(settings)`、`service.set_client(client)`、`window.set_config_complete(complete)`。

- [ ] **Step 2: offscreen 冒烟验证**

Run:
```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -c "
import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from translation_assistant.__main__ import main
app = QApplication(sys.argv)
QTimer.singleShot(200, app.quit)
main()
" 2>&1 | grep -v propagateSizeHints | tail -5
```
Expected: 无异常退出，窗口正常创建（不报配置缺失崩溃）。

- [ ] **Step 3: 提交**

```bash
git add src/translation_assistant/__main__.py
git commit -m "feat: wire QSettings-based config and settings dialog into main"
```

### Task 7: 超时错误文案细化

**Files:**
- Modify: `src/translation_assistant/model_client.py`
- Test: `tests/test_model_client.py`

**Interfaces:**
- Produces: 超时类错误文案明确提示可在设置中调大超时；连接失败文案区分。

- [ ] **Step 1: 写失败测试**

在 `tests/test_model_client.py` 修改 `test_complete_maps_timeout`，断言消息含"超时"与"设置"：

```python
def test_complete_maps_timeout():
    transport = FakeTransport(error=TimeoutError("the read operation timed out"))
    client = HttpModelClient("https://api.example.com/v1", "test-model", "test-key", transport=transport)
    with pytest.raises(ModelRequestError) as exc_info:
        client.complete("系统提示", {"source": "One."})
    assert "超时" in str(exc_info.value)
    assert "设置" in str(exc_info.value)
```

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_model_client.py::test_complete_maps_timeout -q`
Expected: FAIL，当前文案不含"设置"。

- [ ] **Step 3: 实现文案**

在 `HttpModelClient.complete` 的异常处理：`TimeoutError`/`socket.timeout` 类错误消息改为"请求模型服务超时，可在设置中调大超时时间后重试"；`URLError` 且 reason 为超时类也归入此文案；其余 `URLError` 保留"连接模型服务失败"。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_model_client.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/model_client.py tests/test_model_client.py
git commit -m "feat: clarify timeout error message"
```

### Task 8: 粘贴即翻译

**Files:**
- Modify: `src/translation_assistant/ui/main_window.py`
- Test: `tests/test_window.py`

**Interfaces:**
- Produces: `MainWindow` 作为 `input_box` 的事件过滤器，拦截 `QEvent.ClipboardPaste` 后调用 `_on_submit`。

- [ ] **Step 1: 写失败测试**

在 `tests/test_window.py` 追加：

```python
def test_paste_event_triggers_translation(qtbot):
    from PySide6.QtCore import QEvent
    window = MainWindow()
    qtbot.addWidget(window)
    window.input_box.setPlainText("One. Two.")
    with qtbot.waitSignal(window.submit_requested) as blocker:
        window.eventFilter(window.input_box, QEvent(QEvent.ClipboardPaste))
    assert blocker.args == ["One. Two."]


def test_paste_blank_text_does_not_submit(qtbot):
    from PySide6.QtCore import QEvent
    window = MainWindow()
    qtbot.addWidget(window)
    window.input_box.setPlainText("   \n  ")
    with qtbot.assertNotEmitted(window.submit_requested):
        window.eventFilter(window.input_box, QEvent(QEvent.ClipboardPaste))
    assert "请输入英文内容" in window.status_label.text()
```

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_window.py -q`
Expected: FAIL，`MainWindow` 未安装事件过滤器、无 `eventFilter` 拦截粘贴。

- [ ] **Step 3: 实现事件过滤器**

`main_window.py`：`from PySide6.QtCore import QEvent`。在 `_build_ui` 末尾 `self.input_box.installEventFilter(self)`。重写 `eventFilter(widget, event)`：当 `widget is self.input_box` 且 `event.type() == QEvent.ClipboardPaste` 时调用 `self._on_submit()` 并返回 `True`；否则返回 `False`。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_window.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/ui/main_window.py tests/test_window.py
git commit -m "feat: trigger translation on paste via event filter"
```

### Task 9: 字号可调

**Files:**
- Modify: `src/translation_assistant/ui/main_window.py`
- Test: `tests/test_window.py`

**Interfaces:**
- Produces: `MainWindow.font_combo`（`QComboBox`，选项 小/中/大/特大，默认 中）、`MainWindow.apply_font_size(key: str) -> None`（按 key 设置窗口样式表字号）。字号选择写入 `QSettings`。

- [ ] **Step 1: 写失败测试**

在 `tests/test_window.py` 追加：

```python
def test_font_combo_changes_stylesheet(qtbot):
    from PySide6.QtCore import QSettings
    window = MainWindow()
    qtbot.addWidget(window)
    window.apply_font_size("大")
    assert "16px" in window.styleSheet()


def test_font_size_persists(qtbot):
    from PySide6.QtCore import QSettings
    qs = QSettings("translation-assistant", "settings")
    qs.setValue("font_size", "特大")
    window = MainWindow(qsettings=qs)
    qtbot.addWidget(window)
    assert "18px" in window.styleSheet()
```

（`MainWindow.__init__` 接受可选 `qsettings` 参数，默认 `QSettings("translation-assistant", "settings")`，用于读取/写入字号与语法开关状态。）

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_window.py -q`
Expected: FAIL，无 `font_combo`/`apply_font_size`，`MainWindow` 不接受 `qsettings`。

- [ ] **Step 3: 实现字号**

`main_window.py`：`_build_ui` 加 `font_combo`（小=12px/中=14px/大=16px/特大=18px，默认 中）。`apply_font_size(key)` 按映射设置 `self.setStyleSheet(...)`，含 `QLabel, QPlainTextEdit, QLineEdit, QTextEdit, QToolButton, QPushButton, QCheckBox, QComboBox { font-size: <px>px; }` 规则。构造时从 `self._qsettings`（Task 5 已加的参数）读 `font_size` 并 `apply_font_size`；`font_combo` 变化时 `apply_font_size` 并写回 `self._qsettings`。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_window.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/ui/main_window.py tests/test_window.py
git commit -m "feat: add adjustable font size with persistence"
```

### Task 10: 追问输入框支持中文（改 QTextEdit）

**Files:**
- Modify: `src/translation_assistant/ui/result_view.py`
- Test: `tests/test_follow_up.py`

**Interfaces:**
- Produces: `ResultView.question_input` 为 `QTextEdit`（多行）；`_on_question_submit` 改用 `toPlainText()`。

- [ ] **Step 1: 写失败测试**

在 `tests/test_follow_up.py` 追加：

```python
def test_question_input_accepts_chinese_multiline(qtbot, app_env):
    from PySide6.QtWidgets import QTextEdit
    window, coordinator, client = app_env
    _ready(qtbot, coordinator, client)
    _select(window, "s001")
    client.queue("回答。")
    assert isinstance(window.result_view.question_input, QTextEdit)
    window.result_view.question_input.setPlainText("为什么用过去时？\n再问一句")
    with qtbot.waitSignal(coordinator.follow_up_started):
        window.result_view.question_button.click()
    qtbot.waitUntil(lambda: client.inflight >= 3)
    payload = client.calls[-1][1]
    assert payload["question"] == "为什么用过去时？\n再问一句"
    client.release(2)
```

- [ ] **Step 2: 运行确认失败**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_follow_up.py -q`
Expected: FAIL，`question_input` 不是 `QTextEdit`，或中文/多行未透传。

- [ ] **Step 3: 实现**

`result_view.py`：将 `self.question_input` 由 `QLineEdit` 改为 `QTextEdit`，设较小固定高度（如 `setFixedHeight(60)`）与占位提示；`_on_question_submit` 改用 `self.question_input.toPlainText()`。导入 `QTextEdit`。

- [ ] **Step 4: 复跑确认通过**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_follow_up.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/translation_assistant/ui/result_view.py tests/test_follow_up.py
git commit -m "fix: use multiline QTextEdit for follow-up question input"
```

## 收尾

- [ ] **全量测试**

Run: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q`
Expected: 全绿（81 既有 + 新增）。

- [ ] **更新 README**

把"配置模型服务"一节从环境变量改为"在窗口工具栏点'设置'配置"，补充字号与语法开关说明。

- [ ] **提交文档**

```bash
git add README.md
git commit -m "docs: update config/font/grammar-toggle instructions"
```
