# 验收记录

更新日期：2026-11-23。对应 [spec.md](spec.md) 第 10 节验收样例与第 11 节完成定义。

本记录分别列出自动测试、真实模型质量、窗口体验与打包结果，不用其中一种证据替代另一种。
涵盖五轮工作：**第一轮**（T1–T7，核心翻译/解析/追问/窗口/协调器/模型适配）与**第二轮**
（用户反馈的 8 项交互改进，见 [docs/superpowers/specs/](superpowers/specs/) 与
[docs/superpowers/plans/](superpowers/plans/)）；**第三轮**为 2026-11-23 的桌面布局重设计与流式反馈；**第四轮**为统一设置与模型发现；**第五轮**为分类折叠设置和多服务模型注册表，最新状态见第十一节。

## 一、前两轮自动测试基线

环境：Python 3.12.3，PySide6 6.12.0，pytest 9.2.0，pytest-qt 4.5.0，Linux（WSL2）无显示
环境，`QT_QPA_PLATFORM=offscreen`。

命令：`python -m pytest -q`

| 测试文件 | 覆盖内容 | 结果 |
| --- | --- | --- |
| `tests/test_validation.py` | 原文匹配、编号、引用校验、词汇合并、渲染 | 23 通过 |
| `tests/test_analysis_service.py` | 翻译/解析/追问请求组织、JSON 解码、错误传播、换客户端 | 10 通过 |
| `tests/test_task_runner.py` | 状态转移、重试、响应隔离、关闭收尾、语法门控与开启即分析 | 16 通过 |
| `tests/test_window.py` | 输入提交、粘贴即翻译、三部分顺序、逐句展开、选句、重试、纯文本、语法开关、配置就绪、字号、占位与提示 | 34 通过 |
| `tests/test_follow_up.py` | 追问展示、空白拒绝、按句历史、切换清空、中文多行输入 | 8 通过 |
| `tests/test_settings.py` | 配置读取（QSettings）、必需项检查、超时钳制 | 10 通过 |
| `tests/test_settings_dialog.py` | 设置对话框校验与保存 | 4 通过 |
| `tests/test_main_config.py` | 按配置构建客户端、配置读取 | 2 通过 |
| `tests/test_model_client.py` | 请求格式、超时、认证/限流/连接/无效返回转换、超时与连接错误区分 | 12 通过 |
| `tests/test_sample_client.py` | 示例客户端单句/同段多句/多段落翻译与全流程 | 4 通过 |

合计 **123 通过，0 失败**。

## 二、第二轮交互改进（用户反馈 8 项）状态

| # | 需求 | 实现 | 自动测试 | 状态 |
| --- | --- | --- | --- | --- |
| 1 | 粘贴完即自动翻译 | `insertFromMimeData` 子类，覆盖 Ctrl+V/右键/中键/拖放；空白粘贴不提交 | `test_window`（粘贴触发、空白、非文本、无重复提交） | 完成 |
| 2 | 翻译结果更快可见 | 语法开关默认关闭时跳过解析，译文在翻译 API 返回后立即可用；"正在翻译"状态提示 | `test_task_runner`（关闭即跳过解析） | 完成（翻译 API 本身的耗时取决于所用模型，无法消除） |
| 3 | 字号可调 | 工具栏下拉（小/中/大/特大），全局样式表 + 持久化 | `test_window` | 完成 |
| 4 | 窗口内配置大模型 API，取消环境变量 | 设置对话框 → QSettings；保存后运行时换客户端 | `test_settings`、`test_settings_dialog`、`test_main_config` | 完成 |
| 5 | 语法讲解开关，默认关闭 | 复选框默认关；开启对当前译文即时分析 | `test_task_runner`、`test_window` | 完成 |
| 6 | 未配置 API 时开关不可用 | 配置不完整时禁用开关并显示配置提示 | `test_window` | 完成 |
| 7 | 语法讲解超时错误 | 超时文案提示可在设置调大超时；超时与连接/读取中断分别提示；超时可配 | `test_model_client` | 完成 |
| 8 | 追问框支持中文 | `QLineEdit` 改多行 `QTextEdit` | `test_follow_up` | 完成 |

真实用户代理在示例模式下实测确认核心旅程顺畅（粘贴 → 译文 + 免责说明 → 开启语法 → 选句 →
中文追问），并据此修复了未选句时提问无反应、首屏无配置无解释、按钮名不符实、模型 notes 未
展示等问题。

## 三、验收样例状态（spec 第 10 节）

| 编号 | 输入或操作 | 自动测试覆盖 | 状态 |
| --- | --- | --- | --- |
| A01 | 单句被动语态 | `test_validation`、`test_analysis_service`、`test_window`、`test_follow_up` | 自动测试通过；语言质量待真实模型人工核对 |
| A02 | 定语从句与 worth doing | 结构校验覆盖 | 自动测试通过；语言质量待真实模型人工核对 |
| A03 | 两段、bank 一词多义 | `test_validation`、`test_window`、`test_follow_up` | 自动测试通过；语言质量待真实模型人工核对 |
| A04 | 缩写句点、否定保留 | 匹配规则覆盖 | 自动测试通过；语言质量待真实模型人工核对 |
| A05 | 虚拟条件句 | 结构校验覆盖 | 自动测试通过；语言质量待真实模型人工核对 |
| A06 | 空白输入、缺配置、超时、解析失败 | `test_window`、`test_task_runner`、`test_model_client` | 自动测试通过 |
| A07 | 遗漏正文、未知句子 ID、无效引用 | `test_validation` | 自动测试通过（拒绝无效结果） |
| A08 | 任务 A/B 响应逆序 | `test_task_runner` | 自动测试通过 |
| A09 | 解析尝试逆序 | `test_task_runner` | 自动测试通过 |
| A10 | 追问切换句子/任务 | `test_follow_up` | 自动测试通过 |
| A11 | 配置就绪/未配置与示例能力 | `test_window`、`test_settings`、`test_settings_dialog`、`test_sample_client`、offscreen 冒烟 | 自动测试通过；未配置显式提示、开关禁用；示例客户端能力保留（供测试与实测） |
| A12 | Windows 缩放、调整窗口、复制、关闭 | 无显示环境无法执行 | **待办：需 Windows 环境** |

## 四、真实模型质量

**待办。** 需要用户在**设置对话框**中填入可用的模型服务配置（服务地址、模型名、API 密钥；
OpenAI 兼容 Chat Completions 协议）后，单独进行真实翻译、解析与追问验证，记录输入样例、
实际模型、成功阶段与可理解的失败信息。当前仅有测试适配器（假传输）与示例客户端验证协议映射
与流程，不能替代真实服务验收。

## 五、窗口体验

**部分待办。**

- 已验证（offscreen 冒烟 + 真实用户代理）：窗口可启动；四区顺序为译文→语法→词汇→追问；
  粘贴即翻译；语法关闭时隐藏语法/词汇/追问并给出提示；开启语法对当前译文分析；选句后追问
  启用、中文多行可提交；字号可切换；未配置显式提示、开关禁用；失败保留输入/译文。
- 待办（需 Windows 真实显示环境）：100%、150%、200% 系统缩放下文字与按钮可访问；窗口
  调整大小后布局正常；正文可选择复制；关闭等待中的窗口时线程安全收尾；下拉/提示的实际视觉
  效果。

## 六、打包与交付

**待办（需 Windows 环境）。**

- 已创建 `packaging/windows.spec`（PyInstaller 窗口化打包配置，含包隐藏导入）。
- 待办：在 Windows 创建虚拟环境，`python -m pip install -e ".[dev]"` 后 `python -m pytest -q`
  要求退出码为 0；执行 `pyinstaller packaging/windows.spec` 打包并记录产物路径；在未安装
  Python 的目标 Windows 环境启动检查主要流程。

## 七、已知遗留（未修，供后续打磨）

- 追问区不展示历史、提问后不清空输入、不回显问题；重新配置后语法开关不恢复上次偏好。
- 首屏仍显示四个空标题（已用占位提示与禁用的提问按钮缓解）。
- 直接 `except OSError` 之外仍存在少量边界文案/一致性可打磨项（详见提交历史）。

## 八、前两轮阶段结论

自动测试全部通过（123 项），两轮功能（核心业务逻辑 + 8 项交互改进）均已由测试覆盖，真实
用户代理实测核心旅程顺畅。真实模型质量、Windows 窗口体验与打包交付需在对应环境补做，限制
与未完成项已如上如实列出，未以自动测试结果替代。

## 九、第三轮 UI 与流式反馈

日期：2026-11-23。执行记录见 [重设计与流式反馈计划](superpowers/plans/2026-11-23-ui-refresh-and-streaming.md)。本轮按照新的用户反馈接入流式显示，替代 11 月 22 日设计中“本期不做 SSE”的范围限制。

### 已实现

- 英文原文与阅读结果左右对照，可拖动分隔条；译文和语法讲解分别位于两个可滚动页签，词汇与追问放在讲解页。
- 统一浅色桌面样式、正文更大字号、长句换行、顶端对齐，译文页右上角可复制完整译文。
- 动态忙碌指示、阶段文案与已用时间；支持停止等待和清空当前任务，迟到数据不能恢复已清空的内容。
- 真实 Chat Completions SSE 接收；只把正文增量中提取的纯中文译文用于临时预览，完整响应仍需原有结构与原文覆盖校验。
- 翻译提示优先返回 translation 字段，避免必须先回显原文再开始显示中文；兼容服务直接返回普通 JSON，不在错误后自动重复请求。
- 修复窄窗口长译文与讲解被裁切、切换语法清空当前预览的问题。预览扫描器保存词法状态，避免每个增量重扫累计回复。

### 自动验证

新增 `test_streaming.py`、`test_result_tabs.py`、`test_progress_tasks.py`、`test_ui_refresh.py`，覆盖传输、部分字符串与 Unicode、字段顺序、最终校验、双页签/滚动/复制、阶段计时、停止/清空、过期预览和完整流式窗口链路。

最终回归命令：`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q -p no:cacheprovider`，使用临时 `XDG_CONFIG_HOME` 隔离 QSettings。结果记录为 **173 passed，0 failed**；`git diff --check` 通过。测试没有访问真实模型服务。

本地预览解析性能样例：28,063 字符、每块 12 字符，旧实现约 7.23 秒，增量实现约 0.02 秒。该数据仅衡量本地解析，不能代表模型服务的首字或整体响应速度。

### 实际窗口检查与限制

已用实际 PySide6 窗口检查译文、生成中预览、讲解与窄窗口，截图保存在 `work/screenshots/`，截图内容明确标注示例模式。已在无显示环境验证长内容的换行高度和末尾滚动可达。

真实模型的流式兼容性、内容质量及 Windows 下的缩放/视觉效果与打包交付仍需在对应环境验证。本轮没有生成或声称验证 Windows 可执行文件。

## 十、第四轮统一设置与模型发现

日期：2026-11-23。执行计划见 [统一设置](superpowers/plans/2026-11-23-unified-settings.md)。

### 已实现

- 字体、字号、语法讲解、模型服务和超时集中到一个设置窗口；主窗口只保留设置入口。
- 字体从系统字体列表选择，提供恢复系统默认；字号沿用原有档位，保存后立即应用。外观和语法偏好可在没有 API 配置时独立保存。
- 填写服务 URL 和 Token 后，后台 GET 兼容服务的 `/models`；检测期间显示忙碌状态，成功后从非编辑下拉列表选择模型。已有配置保留为当前选择，无须每次打开设置重新检测。
- 连接信息改变后旧模型列表失效；旧检测、已关闭窗口的响应被忽略。检测失败保留已填内容；保存前统一检查，取消不写入配置。
- 服务地址可规范化已复制的 `/chat/completions` 或 `/models` 后缀，保留版本与自定义基础路径。获取列表不代表返回的所有模型都支持文本对话。
- 仅模型连接确实变化时更换客户端；地址尾斜杠、主机大小写与默认端口的等价规范化不会导致修改字号时误停翻译。未配置 API 不会抹掉已保存的语法偏好。
- 检测使用守护线程，退出程序不等待网络超时。模态设置窗口返回后安排释放，避免多次打开的窗口累积至应用退出。

### 验证

最终全量回归 **261 passed，0 failed，进程退出码 0**。命令为 `.venv/bin/python -m pytest -q -p no:cacheprovider`，设置 `QT_QPA_PLATFORM=offscreen`，并使用临时 `XDG_CONFIG_HOME` 隔离真实用户配置。`git diff --check` 通过。

新增覆盖模型列表 GET、URL 规范化、错误转换与 Token 脱敏、跨站重定向隔离、异步检测/过期结果/取消、偏好持久化、保存即时生效、旧配置迁移、检测未结束时进程退出及多次关闭设置后的资源释放。

实际 PySide6 设置界面已检查，示例列表截图为 `work/screenshots/settings-unified.png`。本轮验证使用离线适配器和示例模型列表，没有使用真实 Token 访问供应商；实际检测依赖所选服务提供兼容模型列表接口。Windows 实机与打包验收范围不变。

## 十一、第五轮分类折叠设置与多模型注册

日期：2026-11-23。执行记录见 [分类设置与模型注册表](superpowers/plans/2026-11-23-settings-navigation-model-registry.md)。用户电脑中断后已重新核对工作区、复跑回归并完成本轮收尾。

### 已实现

- 设置左侧按“模型服务 / 外观 / 语法讲解”分类，只显示当前页；页内配置可折叠，高级参数默认收起。
- 模型页分为服务列表与编辑详情，可新增、重命名、删除服务。每个服务独立保存地址、Token、超时和多个已注册模型。
- 检测返回候选模型，用户点击“添加模型”注册，再明确点击“设为当前使用”。浏览、检测和新增不会自动切换当前激活的服务与模型。
- 全局显示唯一当前使用项；相同模型 ID 在不同服务下分别管理。删除当前服务或模型后清空激活项，不自动启用其他服务。
- 编辑先保留在窗口草稿中，切换服务不丢未保存内容；保存才应用全部更改，取消不写入配置。
- 旧单服务配置只读迁移为稳定注册服务并保留有效激活项。显式保存后移除旧连接键，空注册表不复活旧 URL 或 Token。
- 启动读取与设置页统一经过迁移和激活校验；损坏注册表或无效旧连接不会作为可用配置启动。设置页保留异常原数据，明确重新配置后才可替换。
- 检测继续使用守护线程，并检查服务 ID、请求代次、连接快照和窗口状态，防止切换服务后的迟到结果串入其他服务。

### 验证与界面检查

最终全量回归 **330 passed，0 failed，进程退出码 0**；命令为 `.venv/bin/python -m pytest -q -p no:cacheprovider`，在 Linux 设置 `QT_QPA_PLATFORM=offscreen`，并隔离 `XDG_CONFIG_HOME`。`git diff --check` 通过。

新增注册表与运行时集成验证，覆盖多服务、多模型、唯一激活引用、只读旧配置迁移、删除后不回退、损坏配置隔离、切换后客户端生效，以及新增非当前服务不打断翻译。设置交互验证覆盖分类与折叠、跨服务草稿、添加/移除模型、显式启用、取消与异步检测隔离。

独立只读审查未发现重要残留问题；在 760×480 与 14–22px 字号下，主要按钮均可通过当前页的局部滚动访问。实际 Qt 截图：

- `work/screenshots/settings-model-registry.png`：正常尺寸、多服务与多个注册模型。
- `work/screenshots/settings-collapsed.png`：连接配置收起后的模型操作。
- `work/screenshots/settings-registry-narrow.png`：窄窗口布局。
- `work/screenshots/settings-appearance-page.png`：独立外观页。

截图与测试使用示例服务和离线模型列表，未使用用户截图中的凭据，也未调用真实供应商。Windows 实机、真实 API 与打包交付仍需在对应环境验收。

## 十二、第六轮本机账号、翻译记录与智能总结

日期：2026-11-23。用户明确选择本机账号，不部署服务器。执行契约见 [本轮计划](superpowers/plans/2026-11-23-local-accounts-history-summary.md)，功能变动和提交说明见 [迭代记录](iterations.md)。

### 已实现

- 启动先注册/登录，注册成功直接进入阅读窗口；退出账号销毁旧阅读会话并返回登录。所有持久配置、历史和报告按 UUID 分目录隔离，另一个账号不读取旧凭据或输入结果。
- 密码随机盐与 PBKDF2-HMAC-SHA256 派生，账号规范化唯一性、错误凭据和损坏校验数据均给出可读错误。
- 仅第一个注册账号有旧设置继承权，SQLite 与 INI 共同记录一次性迁移状态；重启或删除个人 INI 不把旧全局设置重新带回。
- 设置中“历史记录”与“外观”平级，默认今天，支持其他范围和原文/译文/已有讲解的查看。成功译文先入库，讲解随后更新；重开应用仍存在。
- 删除所选和当前范围分别确认数量；记录不自动清理，删除后的迟到解析不恢复记录。报告独立查看、复制、删除，原记录删除不隐式删除已有报告。
- 总结支持日、月、年与自选日期，显示范围及条目数，确认后使用当前账号已保存的激活模型。预览快照冻结，确认期间的数据变化不扩大发送范围。
- 归纳全部材料后分层合并，输入/中间摘要/最终报告有明确预算，超限或模型错误显式失败；无自动重复计费请求。后台进度与计时、取消、嵌套窗口关闭及过期响应检查防止迟到报告落盘。
- 真实 QSettings 写入失败测试验证缓存回滚、窗口保持打开及恢复后重试，未保存的模型不会进入后续总结调用。

### 自动验证与审查

最终命令：`QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-final-verified .venv/bin/python -m pytest -q -p no:cacheprovider`。结果 **394 passed，0 failed，进程退出码 0**；`git diff --check` 通过。

新增测试覆盖账号重启登录与全部配置隔离、首次迁移幂等、记录/报告 SQLite 重开、日期边界、多选删除确认、正式结果入库、讲解回写、失败与迟到数据隔离、长记录与年度材料完整分段、取消与模型失败、确认快照、窗口关闭、实际设置弹窗退出登录、设置写入失败与重试。

账号仓库及总结流程分别经独立审查；修复确认范围变化、嵌套模态退出、写盘失败假成功和损坏密码摘要问题后，终审规格与代码质量均通过，无重要遗留。未用全量离线测试替代真实模型或 Windows 验收。

### 实际 Qt 窗口和交付限制

示例截图：

- `work/screenshots/local-account-register.png`：本机注册。
- `work/screenshots/settings-history.png` 与 `settings-history-narrow.png`：历史详情、正常与 760×480 窗口。
- `work/screenshots/summary-range.png`：年度范围确认及模型发送提示。
- `work/screenshots/summary-report.png`：可重看的中文报告。

12/14/16/18px 下检查历史删除、复制、总结及设置保存/取消按钮均在窗口范围内。截图中的账号、服务、记录和报告均为明确示例，没有访问真实模型。

本机数据未做磁盘加密；无云同步、密码找回。大量记录目前一次性加载所选范围，后续可做分页/延迟加载。真实报告内容质量、服务商兼容、Windows 系统缩放与打包验收仍待对应环境验证。

## 十三、第七轮 Windows x64 原生构建与便携包交付

日期：2026-11-23。本轮已补上此前缺少的原生 Windows 构建与冻结程序启动证据。执行计划见 [Windows 便携版打包](superpowers/plans/2026-11-23-windows-portable-package.md)。

### 构建环境与实现

通过 WSL interop 调用本机 Windows Python 3.12.10 AMD64，在新建的 Windows 临时虚拟环境安装 PySide6 6.12.0、PyInstaller 6.22.3 与 hooks 2026.10。构建平台为 Windows 11，10.0.26300。全局 Python 安装不变。

修正过时 spec 并增加 PowerShell 重建脚本、PE/运行库验证及 ZIP/SHA-256 归档工具。归档目录包含 `translation_assistant.exe`、整个 `_internal`、README 和 build-info；账号、设置、Token 与翻译数据库不进入交付包。

### 已验证

- Linux 全量离线回归 394 passed，退出码 0。
- Windows 全量离线回归 394 passed，退出码 0；对测试使用随机 QSettings 注册表组织命名空间，完成后清理。Windows offscreen 没有自动枚举系统字体，测试进程显式读取已有 Segoe UI 字体后重跑通过，不是修改产品或安装系统字体。
- 原生 PyInstaller 构建成功，PE Machine 为 x64；Qt 平台插件、SQLite、Python SSL / OpenSSL 与 VC 运行库随目录存在。
- 使用 [smoke_windows.py](../packaging/smoke_windows.py) 从无关目录、去掉开发 Python/Qt PATH 的环境启动 EXE，看到“本机账号”窗口并正常关闭，退出码 0。
- 最终 ZIP 解压至新临时目录，再次执行同样原生窗口启动检查，退出码 0，验证的不只是构建目录。
- ZIP 全部条目通过 CRC，完整目录共 172 个文件条目，47,524,006 字节；没有账号/历史/个人设置文件或开发工作区。Windows 下载副本校验值与项目交付包一致。
- PowerShell 构建脚本原生语法检查和独立只读审查完成，`git diff --check` 通过。

### 产物与限制

`dist/translation_assistant-windows-x64.zip`；同目录 `.zip.sha256`。用户 Windows 下载副本为 `C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261123.zip`。

SHA-256：`aa25d7bb06e5b021381c99072d02b3b7d46877c055944a45c86bb03b0bb52662`。

解压后双击 EXE，保留 `_internal`，无需安装 Python。首次运行按正常逻辑在 Windows 用户目录打开或创建本机账号库；启动检查没有注册虚拟账号，也没有访问模型或写入翻译记录。真实服务质量、其他 Windows 版本、多档缩放和完整人工业务流程仍不以此次启动检查替代。

## 十四、第八轮模型设置反馈修复与 Windows 更新包

日期：2026-11-23。用户试用 Windows 版后反馈模型无法启用、检测结果未记忆及默认图标问题。已复现，执行契约见 [模型修复计划](superpowers/plans/2026-11-23-model-selection-cache-and-icon.md)。

### 已修复与行为

- 从检测结果直接选择后“设为当前使用”可用；明确点击时完成验证、注册与激活，保存才更新实际客户端和主窗口提示。注册列表与候选框以最后一次选择同步。
- 模型目录和所选项作为服务的可选字段持久化，旧 JSON 仍可读取。重新打开不发网络检测，URL/Token 改变后只清空该服务检测缓存，关闭/切换服务的迟到结果仍被隔离。
- 未保存的候选选择不擅自激活；取消不写入；保存失败不启用未落盘配置。空待选项重开时可回显现有激活模型，界面明确区分“当前正在使用”。
- 未保存过列表的旧服务提示检测一次再保存，避免空列表误称“无需检测”。
- Qt QApplication 及 Windows EXE 使用同一蓝色书本 ICO，内含 16–256px 七种尺寸，并作为安装/冻结资源收集。

### 验证证据

- Linux 最终完整回归 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-final-model-fix-all .venv/bin/python -m pytest -q -p no:cacheprovider`，**425 passed，退出码 0**。本地 HTTP 回归只绑定 127.0.0.1，验证时允许回环端口。
- Windows Python 3.12.10 x64 / PySide6 6.12.0 完整回归 **425 passed，退出码 0**，继续隔离测试注册表及 offscreen 字体。新增 31 项涵盖直接启用、保存重开、缓存校验/旧版本兼容、选择同步、失败不注册、取消与图标。
- 本地模拟服务使用实际 HTTP 客户端完成一次 GET `/v1/models`、一次 beta 翻译、重开设置后一次 alpha 翻译；第二次不再检测，主窗口显示正式中文译文，配置状态完整。
- 独立审查选择身份、验证后原子草稿修改、服务切换/过期回调、版本兼容及冻结图标路径；无阻断问题。连接变化提示已修正，正常重开没有待选项时回显当前模型。
- 原生 PyInstaller 重建完成。读取 PE 图标资源，七张内嵌图像的散列与 ICO 帧一致，冻结后的 ICO 与源文件一致。最终 ZIP 下载副本解压后 `smoke_windows.py --require-icon` 返回本机账号窗口、`window_icon_present: true`、退出码 0。
- ZIP 全 CRC 及 SHA-256 验证通过，173 个文件条目、47,518,203 字节，没有用户配置或数据库；`git diff --check` 通过。

### 交付

修复版：`C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261123-fix1.zip`，旧包未覆盖。项目 `dist/translation_assistant-windows-x64.zip` 是同一修复包。

SHA-256：`4d298f18ff6c1d73c862cd529c45629090f87cf4c6d28661b57fe582c4c4c3f3`。

示例窗口图见 `settings-direct-model-use.png` / `settings-saved-models.png` / `application-icon.png`（`work/screenshots/`）。更新时先退出旧程序，完整解压后运行新 EXE；账号与历史继续沿用。旧检测结果若未落盘需在新版中检测并保存一次。未使用用户凭据请求真实供应商。

## 十五、第九轮记住账号与 Windows 自动登录

日期：2026-11-24。用户要求减少重复输入账号密码；执行契约见 [记住登录计划](superpowers/plans/2026-11-24-remember-login.md)。

### 已实现

- 登录/注册支持记住最近账号和可选自动登录，自动登录默认不启用；取消记住账号同时取消自动登录。只在认证成功后保存，失败/取消不改写原偏好，打开登录框不解密回填密码。
- `login-state.json` 中的自动登录材料由 Windows 当前用户 DPAPI 保护，禁止系统交互提示、不使用 LocalMachine 范围。恢复后仍调用 `AccountStore.authenticate`，不根据配置中的 ID 直接进入。
- 启动只恢复一次；普通关闭保留，主动退出清除自动登录、保留记住的账号；切换账号不复活旧会话。失效数据返回手动登录；清除失败时保持当前会话并阻止新账号打开。
- 文件格式和解密材料有版本、字段、类型、大小及账号绑定检查；原子写入失败保留旧文件。非 Windows 禁用自动登录且不保存明文后备凭据。
- 现有模型、账号与历史存储路径保持，新增启动偏好不写入个人模型设置。Windows 启动检查工具支持登录或主窗口，不输出真实账号名。

### 自动验证与审查

Linux 最终命令：`QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-remember-login-final .venv/bin/python -m pytest -q -p no:cacheprovider`，**452 passed，2 skipped**，退出码 0；两个跳过项为 Windows DPAPI 和 Windows 真实记住登录集成。

原生 Windows Python 3.12.10 / PySide6 6.12.0 全量 **453 passed，1 skipped**，退出码 0；跳过项为仅非 Windows 的不可用保护器分支。测试使用临时假账号、独立注册表命名空间及 offscreen 字体，不读取真实用户密码。

真实 DPAPI 对含空字节材料加解密往返通过，损坏材料明确拒绝。临时账号端到端验证成功保存后重建 Store/Controller 能自动进入同一账号，退出后再重建要求密码；还覆盖坏凭据、账号绑定、偏好写入失败、明文缺失、取消不保存、正常关闭与切换隔离。较上轮新增 29 项，共 454 项。

独立审查后修复“清除失败仍继续切换”的会话问题，先红测后修复，复审规格与质量通过。`git diff --check` 通过。示例截图：`work/screenshots/login-remember-account.png`。

### Windows 交付

原生 PyInstaller 构建通过，包含 ctypes/FFI 及完整原有运行时。最终下载包解压后实际显示应用窗口、图标存在，正常关闭退出码 0。ZIP CRC 全部通过，175 个条目、47,627,225 字节，不含 `login-state.json`、账号数据库、个人设置或历史。

新包：`C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261124-login.zip`；项目最新版位于 `dist/translation_assistant-windows-x64.zip`，旧下载包未覆盖。

SHA-256：`70b21220cf0b3870b3cb71d054da5fa7c32a06e2f2a6ec7993019a912031f4ea`。

升级后需正常登录一次并勾选自动登录；恢复依赖 Windows 当前系统用户，不能据此宣称跨设备同步。没有以冻结包启动检查替代真实模型质量或其他 Windows 系统版本验收。

## 十六、第十一轮首尾空白兼容与自动中英互译

日期：2026-11-29。执行契约见 [中英互译计划](superpowers/plans/2026-11-29-bidirectional-translation.md)。

### 已实现与回归范围

- 输入与模型返回的原句统一 CRLF/CR 并清理首尾空白，译文也清理边界空白；空白输入不请求模型。保留内部换行、空白行及严格的正文完整性、句序和段落约束，句子位置仍能切片还原。
- 本地检测全文主要语言，中文译成英文、英文译成中文。普通和流式请求使用相同方向及规范化正文，只发送一次翻译请求，用户原文只进入数据字段。
- 语法、词汇和追问统一学习英文侧，用中文讲解；中译英引用英文译文，英译中引用英文原文。引用和词汇出处继续校验，句子 ID 和上下文绑定保留。
- 输入区支持中英文，译文页签、等待和完成状态随当前任务方向切换；编辑下一次输入不会改变现有结果方向。语法标题、展开/折叠及追问讨论句显示对应英文。
- 历史详情、复制与总结材料逐条标注方向和语种，旧 JSON 记录无需迁移；混合方向记录重开、英文例句归属和长材料分段完整性有回归覆盖。
- 流式预览也清理模型句子边界，避免临时预览丢失段落。独立审查发现的定时器反复扫描全文问题已修复，方向仅在任务原文变化时重算；两项计数回归先红后绿。

### 验证与审查

Linux 最终命令：`QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-bidirectional-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，**525 passed，2 skipped**，共 527 项；跳过项为真实 Windows DPAPI 及原生自动登录。较上一功能轮新增 73 项。

真实 Qt 集成覆盖从输入框提交带尾部回车的中文，到英文译文、英文语法、逐句追问和历史落盘，再接着输入英文得到中文译文；两次正式翻译各保存一条，方向正确切换。所有输入和数据库均为临时示例数据。

独立审查和缓存修复复审的规格、代码质量均通过，无遗留 Critical / Important；复审另运行缓存及完整流程的 3 项回归，全部通过。

### Windows 验证与交付

Windows 11 / Python 3.12.10 x64 / PySide6 6.12.0 原生全量 **526 passed，1 skipped**（非 Windows 平台分支），共 527 项，退出码 0。运行本轮临时 venv 的 `python.exe -I -B -u .build/validate_windows.py <项目路径>`；QSettings 使用随机测试注册表命名空间并清理，offscreen 字体仅在测试进程中加载。未使用真实账号或供应商凭据。

原生 PyInstaller 6.22.3 按现有 `packaging/windows.spec` 构建，使用本轮隔离环境执行 `python.exe -I -B -u -m PyInstaller --noconfirm --clean --workpath <临时work> --distpath <临时dist> packaging/windows.spec`，再运行 `python.exe -I -B -u packaging/create_portable_zip.py <临时dist>/translation_assistant dist`。全部通过，源码/测试/打包文件的构建前后快照一致。

新 Windows 包：`C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261129-bidirectional.zip`，旁边有匹配文件名的 `.zip.sha256`；项目 `dist/translation_assistant-windows-x64.zip` 为同一包，旧下载包保留。ZIP 共 175 项、47,633,130 字节，CRC 与两处 SHA-256 校验通过，无账号、模型设置、登录偏好或历史数据文件。

SHA-256：`bc0e0c7eb332f0b458299b76a8c3365f020311c6fffa21b10f5cb865418c7104`。

从新下载 ZIP 解压后，运行 `python.exe -I -B -u -X utf8 packaging/smoke_windows.py <解压目录>/translation_assistant.exe --require-icon`，实际显示本机账号窗口，应用图标存在、正常关闭退出码 0。EXE 内七种图标帧与冻结 ICO 均与源码一致。测试和构建期间只用临时示例数据；启动检查按正常程序逻辑打开本机账号入口，不注册账号或发出翻译请求。

完整解压新版运行，账号、个人设置与历史路径沿用；用户数据不在程序 ZIP 中。

### 限制

语言识别按汉字数与英文单词数判断全文主语言，不做语义理解；中英比例接近、短引用或多术语文本可能误判，其他语言未提供专门识别。旧混合语言记录也按该规则显示。未使用真实 Token 访问供应商，翻译/讲解的线上质量仍需实际使用验证。

## 十七、第十二轮粘贴自动翻译兼容兜底

日期：2026-11-30。用户报告正文粘贴成功但不自动翻译；原源码和 11/29 冻结版本的普通路径均能工作，没有直接复现用户环境的原始原因。

已将五个显式入口统一到粘贴命令层：`Ctrl+V`、`Shift+Insert`、右键菜单、粘贴按钮及 `paste()`。内容写入后明确通知一次，并抑制命令内重复 MIME 通知。直接 MIME 插入仍可触发；普通手打、程序赋值、撤销不发起自动翻译；粘贴后整段输入为空或没有插入任何内容时也不发请求。

专项回归 30 项，包括真实菜单事件、MIME 通知缺失的故障注入、同文替换/连续粘贴、空白/非文本，以及中英双向的译文生成、请求只发一次和历史只写一次。旧逻辑在故障注入场景中 10 项失败，这证明结构性兜底缺口，不冒充用户现场根因。审查发现并修复菜单期间输入框销毁导致的已删除对象异常，新增回归先红后绿。

Linux 最终命令 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-paste-final-verified .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，**555 passed、2 skipped**；Windows 隔离快照全量 **556 passed、1 skipped**，退出码均为 0，共 557 项。Windows qwindows 私有 station 的粘贴专项 **30 passed**，另有 SampleClient 双语全链路 8 例通过。

独立规格与质量审查通过；菜单生命周期修正后复审另跑 3 项通过，无遗留重要问题。`git diff --check` 通过。

### Windows 交付

隔离快照使用 Python 3.12.10 / PySide6 6.12.0 / PyInstaller 6.22.3 原生构建。按现有 `packaging/windows.spec` 与 `create_portable_zip.py` 生成新包，验证和构建期间的源/测试/打包快照一致；新冻结入口与五个相关模块、七种 EXE 图标及 Qt ICO 检查通过。

`C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261130-paste-fix.zip`，同名 `.zip.sha256`，旧下载保留；项目 `dist/translation_assistant-windows-x64-20261130-paste-fix.zip` 与通用最新 ZIP 是同一内容。**175 项、47,632,183 字节**，CRC、运行时、各副本和实际文件名的校验文件均通过，不包含本机账号、模型配置、登录状态或历史数据。

SHA-256：`7a24b867310168aec524caa9ce5a878dcfbeb8d1f002e40557d31e1f6f9faf2e`。

实际 Downloads 新包重新解压到全新空目录，以隔离 `USERPROFILE` 在默认桌面，通过临时包装器执行原始 `packaging/smoke_windows.py <解压目录>/translation_assistant.exe --require-icon --expect login`（Python 使用 `-I -B -u -X utf8`），显示本机账号登录窗口，图标存在、应用退出码 0；不注册或翻译，也不读取真实用户配置。首次临时验证有 `WinError32` 目录回收失败；包装器仅对临时回收容错，第二次全新目录启动及回收均通过。产品与正式构建脚本没有因验证工具问题而改动。本轮 Windows 临时环境、快照、隔离 profile 及示例数据已全部清理。

证据范围为显式入口及漏 MIME 通知的故障注入；用户现场原始根因尚未直接复现。没有将第三方工具模拟普通逐字输入的特殊方式列为已验收。

## 十八、0.2.0 桌面精读与学习

| 入口 | 验收情景与期望 |
| --- | --- |
| 原文区 | 粘贴自动翻译继续可用。将混合文本手动设为英译中或中译英时，重新提交采用所选方向。重试、语法、追问、重新打开的历史和报告使用任务的方向。 |
| 译文与语法 | 点击两侧文本可定位同一句，开头空白、重复译句及 emoji 不错位。选语法片段显示对应引文、作用和修饰对象。通过主干及逐步还原阅读长句，缺少可靠片段对齐时定位整句。 |
| 朗读 | 单词与选中句子都朗读英文一侧，可选正常或慢速。可展示模型提供的 IPA 及保留英文原词的断句、重音提示。没有英语语音时给出设置提示。 |
| 历史与学习 | 从主窗进入并返回仍能继续阅读。日期范围内搜原文、译文、关键词；收藏句子后可只看收藏。删除前核对范围，生词本保存的双语例句和已存报告保留。 |
| 今日复习 | 从词汇卡一键保存词义与例句，相同词义和例句防重复。收藏句和生词可先回忆再揭示答案；每天最多五项，复习进度及下次日期按账号保存。 |
| 术语与领域 | 配置独立于账号之间，保存后新任务使用领域和匹配当前方向的术语。取消设置、重试旧任务及缺少新字段的历史数据均可继续工作。 |
| 选文速译 | 用户开启快捷键后，Windows 小窗接收当前选区并翻译，主窗口草稿和任务保留。快捷键占用时尝试备用组合，主窗显示实际可用键位；无可用选区时小窗支持粘贴。关闭及切换账号丢弃迟到结果。 |
| 试译与诊断 | 选中待注册或已注册模型后，用固定英文样句发起一次真实协议请求，显示返译中文和耗时。成功或失败均不激活模型、不记入历史。取消或切换草稿后忽略旧响应。导出仅含界面列出的版本、运行环境、模型代号、阶段、错误分类及试译状态。 |

实际验证命令、平台结果、安装包及已知限制见[第十三轮迭代记录](iterations.md#第十三轮--桌面精读与学习-020)。
