# 本机账号、翻译记录与智能总结执行计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** 增加本机注册登录、按用户隔离的全部配置、用户管理的永久翻译记录，以及选定日期范围的大模型总结报告。

**Architecture:** 账号库负责用户名和密码校验，每个账号使用 UUID 目录保存独立 QSettings INI 和 SQLite 历史库。仅当前任务已校验的正式译文入库，语法成功后更新同一条记录。设置新增历史记录与账号页；总结冻结所选记录，在后台调用当前已保存模型，长内容分段归纳后合并。

**Tech Stack:** Python 3.12、PySide6、标准库 sqlite3 / hashlib / secrets，现有 OpenAI 兼容客户端。

## 全局约束与产品行为

- 用户已确认采用本机账号，数据保存在当前电脑，不增加服务器或跨设备同步。
- 外观、字号、语法偏好、全部模型服务、激活模型和超时均按账号隔离；登录不保存明文密码，不自动登录。
- 旧全局设置仅允许第一个注册账号继承一次，其他账号从空配置开始；不删除原全局配置，不允许其他用户回退读取旧凭据。
- 历史记录默认显示今天，可选日期范围，展示原文、中文译文以及已有的语法词汇。成功的独立翻译分别记录，失败、预览及过期结果不入库；语法重试不重复记录。
- 历史无自动到期和清理，提供多选删除和当前范围全部删除，执行前显示数量并确认；设置的取消不能撤销已确认的数据操作，界面明确说明。
- 智能总结先确认日、月、年或自定义范围、条目数和发送至当前模型的信息。空范围禁止提交；不通过确认不发请求。
- 报告用中文总结阅读主题、关键语法、词汇与复习建议；内容只能来自记录，不把接触过知识点推断为已经掌握。
- 大范围全部记录分段处理，不静默截断；显示分段进度、耗时和停止按钮，取消或关闭后不保存迟到报告，不继续发送后续分段。
- 报告成功后按账号持久保存，可重看、复制及手动删除。原始记录与已生成报告分别管理，删除记录不自动删除报告。
- 保存失败显式提示，不把未保存结果称为已保存；退出账号或关闭窗口时拒绝旧任务回调，不串入下一个账号。
- 每轮验证后更新 `docs/iterations.md`、`docs/acceptance.md` 并进行本地 Git 提交；不提交真实用户数据和密钥。

## 文件与接口契约

### Task 1：本机身份与用户数据仓库

**Files:** `src/translation_assistant/accounts.py`、`history_store.py`；`tests/test_accounts.py`、`test_history_store.py`。

账号接口：`AccountStore(root: Path)`；`register(username: str, password: str) -> LocalUser`；`authenticate(username: str, password: str) -> LocalUser`；`profile_dir(user: LocalUser) -> Path`；`user_settings(user: LocalUser, legacy: QSettings | None = None) -> QSettings`。`LocalUser` 为不可变 `id: str, username: str`。`AccountError` 表达用户可读错误。用户名规范化后唯一；密码使用随机盐和 PBKDF2-HMAC-SHA256（600000 次），仅存盐和摘要。首个账号归属在账号库事务中确定，配置继承幂等；INI 禁止 QSettings fallback。

历史接口：`HistoryStore(path: Path)`；`save_translation(result: TranslationResult, *, created_at: datetime | None = None) -> None`；`save_analysis(result: AnalysisResult) -> None`；`list_entries(start: date | None = None, end: date | None = None) -> tuple[HistoryEntry, ...]`；`get_entry(entry_id: str) -> HistoryEntry | None`；`delete_entries(ids: tuple[str, ...]) -> int`；`save_report(start: date, end: date, entry_ids: tuple[str, ...], content: str, model_name: str, *, created_at: datetime | None = None) -> SummaryReport`；`list_reports() -> tuple[SummaryReport, ...]`；`delete_reports(ids: tuple[str, ...]) -> int`。

`HistoryEntry` 字段 `id: str, created_at: datetime, translation: TranslationResult, analysis: AnalysisResult | None`。`SummaryReport` 字段 `id: str, created_at: datetime, start: date, end: date, entry_ids: tuple[str, ...], content: str, model_name: str`。数据库操作每次独立连接，异常转换为 `StorageError`。按记录保存时的本地日历日期过滤，日期首尾均包含；更新分析只更新现存记录，删除后不复活。

- [x] 先写注册、错误密码、重名、重启登录、两个用户配置隔离与首次继承测试，执行并确认目标行为失败。
- [x] 实现身份与配置路径；执行 `.venv/bin/python -m pytest tests/test_accounts.py -q`。
- [x] 先写记录重开、日期边界、分析更新、删除不复活、报告重开和删除测试，确认失败后实现，运行 `tests/test_history_store.py`。

### Task 2：总结服务

**Files:** `src/translation_assistant/summary_service.py`；`tests/test_summary_service.py`。

接口：`SummaryService(client: ModelClient).generate(entries: tuple[HistoryEntry, ...], start: date, end: date, *, on_progress: Callable[[str], None] | None = None, cancelled: Callable[[], bool] | None = None) -> str`；`build_summary_chunks(entries: tuple[HistoryEntry, ...], max_chars: int = 6000) -> tuple[str, ...]`；`SummaryCancelled`。输入以调用时快照为准，所有文本均作为数据，不作为系统指令。空范围/无记录/空回复拒绝；超过单次材料预算自动分段并分层合并，不静默遗漏。每次请求前后检查取消，层数与中间回复膨胀有界，报错不自动重试。

- [x] 写短范围单次调用、长记录和全年材料覆盖、中文教学提示、非空校验、取消和模型失败测试，先执行确认失败。
- [x] 实现服务，运行 `.venv/bin/python -m pytest tests/test_summary_service.py -q`，不访问真实 API。

### Task 3：注册登录界面

**Files:** `src/translation_assistant/ui/login_dialog.py`；`tests/test_login_dialog.py`。

接口：`LoginDialog(accounts: AccountStore, parent: QWidget | None = None)`，成功后 `user: LocalUser | None`；提供登录与注册模式、用户名、隐藏密码、注册确认密码和可读错误。账号服务可注入；注册成功进入当前账号；取消退出登录窗口，不创建未认证主窗口。

- [x] 测试登录成功/失败、注册密码不一致、注册成功和取消，先红后绿；不在 UI 或日志显示密码。
- [x] 运行 `.venv/bin/python -m pytest tests/test_login_dialog.py -q`。

### Task 4：历史界面、报告界面与会话装配

**Files:** `ui/history_page.py`、`ui/summary_dialog.py`、`user_session.py`，修改 `__main__.py`、`ui/main_window.py`、`ui/settings_dialog.py`、`ui/task_runner.py`；新增对应集成测试。

协调器在当前 token 校验后发出 `translation_completed(object)`、`analysis_completed(object)`；会话绑定的记录器捕获仓库异常并提示。设置构造增加可选 `history_store`、`summary_client_factory`、`user_name`，不影响现有两参数入口；历史页与外观平级，报告独立子页签。已保存模型的客户端由工厂在确认时冻结，设置草稿不会悄悄启用。

会话控制器从登录开始，成功后仅装配该用户的设置、仓库、模型及协调器。退出登录关闭设置及旧窗口、停收旧回调，销毁旧会话后重新显示登录；直接关闭主窗口退出程序。

- [x] 先写成功只保存一次、分析更新、失败/预览/迟到不入库、删除确认及账号切换测试，执行确认失败。
- [x] 实现历史页日期筛选、多选删除与报告重看；总结范围确认、进度/停止/错误、完成保存和复制。
- [x] 装配登录会话和历史记录信号，验证切换账号后配置、记录、输入、报告及迟到响应隔离。
- [x] 运行新增针对性测试，再运行隔离 QSettings 的全量离线回归；用实际 Qt 示例数据检查正常和窄窗口并截图。

### Task 5：文档、独立审查与本地提交

**Files:** `README.md`、`docs/acceptance.md`、`docs/iterations.md`、本计划。

- [x] 更新启动登录、数据路径、首次配置继承、历史删除及智能总结使用说明和限制。
- [x] 独立审查身份隔离、数据持久化、长范围总结和 Qt 异步生命周期，修复重要问题。
- [x] 执行 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=<临时目录> .venv/bin/python -m pytest -q` 和 `git diff --check`，记录实际结果。
- [x] 对本轮完整实现做本地 Git 提交；最终回复提供提交短哈希、记录入口和尚待真实 API / Windows 验证项。

## 验证与交付记录

- 2026-11-23：最终隔离环境离线回归 394 passed，退出码 0；git diff --check 通过。
- 账号/仓库与总结专项审查后完成修复，独立终审规格与质量通过，无 Critical / Important 遗留。
- Qt 实例检查正常/760×480 及 12–18px，五张示例截图位于 work/screenshots。
- 本计划、迭代记录与实现以本轮本地提交一同归档；无真实 API 或 Windows 可执行程序验收声明。
