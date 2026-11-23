# 翻译窗口重设计与渐进反馈执行计划

日期：2026-11-23。依据：用户当前截图与“布局混乱、翻译静态等待”的反馈。

## 目标与设计

- 保持 Python + PySide6 桌面应用及既有配置、重试、词汇和追问功能。
- 参考 Google Translate 与 DeepL 的原文/译文对照，左侧英文原文，右侧中文译文与语法讲解两个页签；使用可拖动分隔条。
- 语法、词汇和追问作为同一学习页的内容。结果顶对齐、长文独立滚动，空状态不堆积四个标题。
- 工具栏集中设置、字号、语法开关；输入区保留粘贴即译与手动翻译，增加复制译文与停止等待。
- 等待期间使用真实阶段、动态忙碌指示和已用时间，不生成虚假的百分比。
- 真实模型流式接收增量，提取临时纯中文译文；完整回复仍通过既有校验才成为正式结果。

## 已确认的原因

当前 MainWindow 将输入和 ResultView 垂直排列，ResultView 内各区域没有顶端对齐和滚动约束，空标题及空间分配造成大量空白。HTTP 层执行 `response.read()` 后才返回，业务层只在完整 JSON 收到后解析，因此只有阶段开始和完成两种可见变化。

## 并行任务与接口

1. 后端：`model_client.py`、`analysis_service.py`、新增 `streaming.py`，以及对应测试。增加 `HttpModelClient.stream_complete(system_prompt, payload, on_delta) -> str`；增加 `AnalysisService.translate_progress(task_id, source, on_preview) -> TranslationResult`。回调为累计纯译文预览，保留原有完整调用兼容性。
2. 结果页：`ui/result_view.py` 与 `tests/test_result_tabs.py`。提供两个 QTabWidget 页面、独立滚动、纯文本选择复制、语法逐句展开和既有追问。保留公开属性和信号，增加 `show_translation_preview(text)`。
3. 主窗口及协调器：`ui/main_window.py`、`ui/task_runner.py`、新增样式文件，以及 `tests/test_ui_refresh.py`、`tests/test_progress_tasks.py`。接入进度回调、动态反馈、停止等待和源文/结果分隔布局。

所有增量、完成和错误均检查任务和尝试身份。停止等待使当前身份失效；不承诺撤销供应商已经接受的请求。流式预览不能被误认为已校验结果，出错或切换任务后须清理。测试客户端以及返回普通 JSON 的服务仍可使用。

## 验证与交付

- [x] 先验证 SSE、多字节/转义字符串、当前不完整译文和完整结构校验的失败测试。
- [x] 验证预览在完成前可见、旧任务/重试预览被隔离、停止后不再更新。
- [x] 验证左右分隔布局、两个结果页、复制、滚动、忙碌状态及阶段计时。
- [x] 使用临时 XDG_CONFIG_HOME 隔离 QSettings，运行相关测试，再完整回归。
- [x] 使用实际 PySide6 窗口截图检查等待中、译文和讲解；用长文回归检查裁切与滚动；不以 HTML 草图代替桌面程序。
- [x] 更新 README 和验收记录，明确真实供应商与 Windows 仍需实机验证的范围。

## 结果

已完成代码与窗口检查；全量回归 173 项通过。独立审查发现的长文裁切、开关丢失预览及预览重复扫描问题已修复。真实 API 与 Windows 实机验收范围见 [acceptance.md](../../acceptance.md)。

参考：[Google Translate](https://support.google.com/translate/answer/6142478?co=GENIE.Platform%3DDesktop&hl=en)、[DeepL](https://www.deepl.com/en/translator)、[Chat Completions SSE](https://developers.openai.com/api/reference/resources/chat/subresources/completions/streaming-events)。
