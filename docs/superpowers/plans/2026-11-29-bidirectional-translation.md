# 首尾空白兼容与中英自动互译执行计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 输入首尾多余空白不再触发跨段报错，并按原文语言自动进行英译中或中译英。

**Architecture:** 请求前统一行尾、清理边界空白；模型原句使用相同清理规则后精确匹配，保留内部段落和位置约束。共享本地语言检测确定全文方向，翻译请求明确携带源/目标语言；英语教学文本由方向决定。历史数据结构保持兼容，界面与总结共用同一方向规则。

**Tech Stack:** Python 3.12、PySide6、现有 Chat Completions 客户端与 pytest/pytest-qt；不增加依赖。

## Global Constraints

- 只清理首尾空白和统一 CRLF/CR；不得合并内部空白行、遗漏正文或放松句序校验。
- 中文输入译英文，英文输入译中文；混合文本按中文字符数与英文单词数判断主语言，数量相同时优先中文；无语言线索时沿用英译中。
- 原文只作为请求数据，系统提示不插入用户正文；流式/普通请求使用相同方向，失败不自动重复调用。
- 语法、词汇和追问始终用中文讲解英语；中文输入时英文译文是被讲解、被引用的文本。
- 使用现有用户配置、历史库和模型；保留旧记录可读性，不引入云端或移动端工作。
- 更新迭代与验收记录，验证后做本地 Git 提交；不使用或提交真实用户数据。

## Task 1: 输入及模型原句的边界空白兼容

**Files:** `src/translation_assistant/validation.py`、`tests/test_validation.py`。

**Interfaces:** 提供 `normalize_source(source: str) -> str`；`parse_translation` 保留 `original_source`，`normalized_source` 与句子位置使用清理后的原文。

- [x] 先复现 `source="One.\n"`、模型 `sentence.source="One.\n"` 的报错；新增单/多回车、CRLF、首尾空格/制表与 Unicode 空白测试。
- [x] 运行 `.venv/bin/python -m pytest -q tests/test_validation.py`，确认新场景失败。
- [x] 实现 `source.replace("\r\n", "\n").replace("\r", "\n").strip()`；模型句子的 source 使用同一函数，translation 清理首尾空白并拒绝空值，再执行原有精确匹配。
- [x] 原有内部跨段、遗漏、顺序与引用测试继续通过，检查 offset 切片仍等于句子原文。

## Task 2: 双向翻译与英文讲解业务流程

**Files:** 新增 `src/translation_assistant/languages.py`、`tests/test_bidirectional.py`；修改 `analysis_service.py`、`prompts.py`、`validation.py` 的解析引用检查、`model_client.py` 的示例模式。

**Interfaces:** `direction_for(source: str) -> TranslationDirection`；方向提供 `source_language` / `target_language`（`zh` / `en`）、`source_label`、`translation_label`、`label` 及 `english_text(source: str, translation: str) -> str`。不改变 `TranslationResult` 的存储字段。

- [x] 先写中/英文、含英文术语的中文、含简短中文引用的英文、繁体中文及无语言线索的检测测试。
- [x] 普通/流式业务测试断言 `payload["source_language"]`、`payload["target_language"]` 和规范化正文，且只有一次模型请求；空白输入不请求模型。
- [x] 实现共享方向规则与固定双向提示；两种调用复用同一个请求构造函数。
- [x] 解析请求和追问携带英文教学文本；中文输入时 `quote` / `surface` 必须出现在英文译文中，错误引用继续拒绝。测试覆盖完整翻译→解析→追问及双向切换。
- [x] 示例模式支持两种翻译提示，明确标识样例；中译英样例输出英文教学文本。

## Task 3: 主窗口与结果视图

**Files:** `ui/main_window.py`、`ui/result_view.py`、相关窗口/页签测试。

**Interfaces:** 使用 Task 2 的 `direction_for`；方向取当前任务快照原文，不随用户编辑下一次输入而改变旧结果。

- [x] 先写测试：中文输入时显示“英文译文”、流式等待文案一致；英文输入显示“中文译文”；中英连续任务之间正确切换。
- [x] 输入区提示支持中英文，提交清理首尾空白；空白输入给出通用提示。
- [x] 结果页签与完成提示随任务方向更新，语法句子标题和追问讨论文本使用 `direction.english_text(...)`。
- [x] 检查复制、语法开关、失败/重试、过期预览隔离及小窗口阅读交互的现有回归。

## Task 4: 历史、智能总结与交付验证

**Files:** `ui/history_page.py`、`summary_service.py`、历史/总结测试；`README.md`、`docs/acceptance.md`、`docs/iterations.md`。

- [x] 先写混合方向记录的持久化重开、历史详情/复制与总结材料测试；旧英文记录仍显示正确。
- [x] 历史详情按方向标记原文、译文，语法对应英文教学文本；总结材料按每条记录的方向标注，使用“英文引用”描述语法引用。
- [x] 定向测试后执行 Linux 全量离线回归与 `git diff --check`；独立审查规格和代码，修复重要问题后复核。
- [x] 使用隔离 Windows 环境运行原生回归，按已有 `windows.spec` 生成新便携包，核对 ZIP/散列并解压启动。
- [x] 更新文档，记录实际命令、结果与检测/实机验证限制；完成本地 Git 提交。

## 执行结果

核心功能、历史/总结和独立审查已完成；最终 Linux 全量为 525 passed、2 skipped（Windows 专属），Windows 原生为 526 passed、1 skipped（非 Windows 分支），共 527 项。审查发现的计时器重复全文扫描已修复并通过复审。新 Windows ZIP 已构建、复制并解压启动验证，175 项、47,633,130 字节，SHA-256 为 `bc0e0c7eb332f0b458299b76a8c3365f020311c6fffa21b10f5cb865418c7104`。产物和限制见迭代/验收记录。
