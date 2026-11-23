# 迭代记录

每轮完成后补充本文件，并在本地 Git 提交。提交历史中的说明与本文件共同记录功能演变。

## 2026-11-23：阅读界面、流式翻译与多模型设置（第三至第五轮补记）

此前三轮已经完成但尚未提交，本次按最终相互依赖的实现统一归档，不虚构此前的独立提交。

**本地提交：** `84314e9` — `feat: redesign reading UI and add multi-service model settings`。

**用户需求：** 整理翻译界面；改善静态等待；集中全部设置；配置 URL 与 Token 后检测模型；设置分类折叠；注册多个服务和模型，并选用其中一个。

**实际改动：**

- 原文与结果左右对照，中文译文和语法讲解分为页签，支持复制、滚动、调整字号。
- 接入真实 SSE 译文预览、动态阶段与计时、停止等待；完整回复继续进行结构和原文覆盖校验。
- 统一字体、字号、语法偏好及模型配置，设置分类导航、局部滚动和折叠分组。
- 模型发现、多服务和多模型注册、明确选用唯一模型；草稿保存与取消、旧配置迁移及迟到响应隔离。
- 修复多次打开设置时临时窗口未及时释放的问题。
- 新增根目录 `AGENTS.md`，持久化每轮记录、验证及本地提交的协作约定。

**验证：** `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-baseline-accounts .venv/bin/python -m pytest -q`，结果 **330 passed，退出码 0**。提交前另运行 `git diff --check`。

**详细记录：** [验收记录第九至十一节](acceptance.md)、[流式反馈计划](superpowers/plans/2026-11-23-ui-refresh-and-streaming.md)、[统一设置计划](superpowers/plans/2026-11-23-unified-settings.md)、[多模型注册计划](superpowers/plans/2026-11-23-settings-navigation-model-registry.md)。实际 Qt 示例截图位于 `work/screenshots/`。

**限制：** 验证使用离线适配器及 Linux Qt；真实供应商、Windows 实机缩放与 PyInstaller 交付仍需对应环境验收。

## 2026-11-23：本机账号、翻译记录与智能总结（第六轮）

**用户需求：** 查看今天及其他日期的翻译，记录由用户决定何时删除；在设置中增加与外观平级的历史记录页，并支持按日、月、年或自选日期确认后生成 AI 报告；增加本机注册登录，每个账号拥有独立的所有配置。每轮完成需记录并做本地 Git 提交。

**本地提交说明：** `feat: add local accounts, translation history and AI reports`（本节随实现一起提交，具体哈希见 Git 历史及交付回复）。

**实际改动：**

- 本机注册、登录、退出和切换账号；密码使用随机盐与 PBKDF2-HMAC-SHA256（600000 次）派生摘要。每个账号的模型服务、激活模型、外观、语法偏好、记录和报告保存于独立 UUID 目录。
- 首个注册账号幂等继承一次旧全局设置，其余账号从空配置开始；个人设置禁止全局回退，清空或删除个人配置后不会重新继承旧 Token。
- 设置增加“历史记录”与“账号”。历史默认今天，支持本月、今年、全部、自选日期和刷新；选择后查看完整原文、中文译文与已有语法词汇。
- 正式译文通过校验且请求仍有效时保存一次，语法完成后更新同条记录。预览、失败、停止和退出账号后的迟到结果不会保存；语法回写不恢复已删除记录。
- 多选删除和当前范围删除都显示数量并确认，无自动过期或清理。已有报告独立保留，可单独重看、复制及手动删除，历史操作立即生效的行为在界面说明。
- 智能总结先确认日/月/年/自选范围、记录数、当前已保存模型及发送内容；冻结预览快照。记录在确认期间新增或改变，不会悄悄扩大发送材料。
- 长内容按材料预算分段归纳和分层合并，不静默截断；显示进度与耗时，可停止。每次请求前后及写报告前检查取消，关闭或退出账号后不继续后续请求、不保存迟到报告。
- 设置写盘失败时保留窗口并提示，恢复已生效配置；损坏账号摘要转换为可读错误。关闭主窗口或退出会话同时关闭设置与嵌套总结弹窗。
- 更新 README、原设计/规格的迭代入口和执行计划；忽略 SQLite 用户数据及临时协作报告。

**验证：** `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-final-verified .venv/bin/python -m pytest -q -p no:cacheprovider`，**394 passed，退出码 0**；`git diff --check` 通过。共新增 64 项测试，另更新已有窗口替身以覆盖关闭生命周期。独立终审的规格与代码质量均通过，无 Critical / Important 遗留。

**实际窗口：** 用示例数据检查正常尺寸与 760×480；12/14/16/18px 下历史操作和设置保存按钮均在窗口内可访问。截图为 `work/screenshots/settings-history.png`、`settings-history-narrow.png`、`summary-range.png`、`summary-report.png`、`local-account-register.png`。

**限制：** 本机账号不提供跨设备同步或密码找回，数据文件未做磁盘加密。总结的语言质量和供应商兼容性未通过真实 API 验收；Windows 实机、缩放与 PyInstaller 交付仍待对应环境验证。大量历史/报告目前按范围一次性加载，分页或延迟读取可在后续迭代优化。

**详细记录：** [第六轮执行计划](superpowers/plans/2026-11-23-local-accounts-history-summary.md)、[验收记录](acceptance.md)。

## 2026-11-23：Windows x64 便携版交付（第七轮）

**用户需求：** 打包 Windows 版本，先在本机使用。

**本地提交说明：** `build: deliver verified Windows x64 portable package`，本记录随构建脚本与配置一同提交，二进制产物在被忽略的 `dist/` 中。

**实际改动：**

- 更新旧 PyInstaller spec，移除 `cipher`、`a.zipped_data` 和 `a.zipfiles`，以 spec 所在目录推导绝对源码路径，使用现代 windowed onedir，禁用 UPX。
- 新增 PowerShell 构建入口、固定 PySide6 6.12.0 / PyInstaller 6.22.3 依赖、完整运行时归档与 SHA-256 工具，以及真实 Windows 登录窗口启动检查脚本。
- 通过 WSL interop 使用现有 Windows Python 3.12.10 x64，在独立临时环境构建；没有改动全局 Python 安装。
- ZIP 包含整个 `translation_assistant/` 目录、EXE、`_internal`、使用说明和构建版本；不包含账号数据、Token、翻译记录、测试或源码工作区。
- 交付包复制到 Windows 下载目录的新日期文件，没有覆盖已有下载。

**验证：**

- Linux 离线回归 **394 passed**，退出码 0。
- Windows 11（10.0.26300）Python 3.12.10 x64 离线回归 **394 passed**，退出码 0。测试将全局 QSettings 隔离到随机专属注册表命名空间后清理；Windows offscreen 字体库为空，测试进程从系统现有 Segoe UI 文件加载字体，未修改系统字体或产品逻辑。
- 原生 PyInstaller 构建成功；x64 PE 与 Qt `qwindows.dll`、SQLite、OpenSSL 运行库检查通过。
- 构建目录和最终 ZIP 新解压目录各启动一次，均看到“本机账号”原生窗口，正常关闭后退出码 0；启动环境去掉开发 Python/Qt 路径、仅保留 Windows 系统 PATH，工作目录与程序目录无关。
- ZIP CRC 全部通过，共 172 个条目；最终归档和 Windows 下载副本均核对 SHA-256。PowerShell 脚本语法及 `git diff --check` 通过。
- 独立只读审查核对构建入口、路径、完整归档与启动检查；校验值在交付前重新核对，不把 ZIP 和校验文件的分别替换称为事务式原子提交。

**交付：**

- 项目：`dist/translation_assistant-windows-x64.zip`，47,524,006 字节（约 48 MB）。
- Windows：`C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261123.zip`；对应 `.zip.sha256` 同目录。
- SHA-256：`aa25d7bb06e5b021381c99072d02b3b7d46877c055944a45c86bb03b0bb52662`。

**限制：** 已验证当前 Windows 11 主机启动，没有用真实模型服务做联网验收，没有覆盖其他 Windows 版本或多档系统缩放。启动检查按正常程序逻辑打开或创建用户目录的空账号库，不声称隔离了真实程序的数据目录；未注册测试账号或写入测试翻译。

**详细记录：** [Windows 打包执行计划](superpowers/plans/2026-11-23-windows-portable-package.md)、[验收记录](acceptance.md)。
