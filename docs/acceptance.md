# 验收记录

更新日期：2026-11-23。对应 [spec.md](spec.md) 第 10 节验收样例与第 11 节完成定义。

本记录分别列出自动测试、真实模型质量、窗口体验与打包结果，不用其中一种证据替代另一种。
涵盖两轮工作：**第一轮**（T1–T7，核心翻译/解析/追问/窗口/协调器/模型适配）与**第二轮**
（用户反馈的 8 项交互改进，见 [docs/superpowers/specs/](superpowers/specs/) 与
[docs/superpowers/plans/](superpowers/plans/)）。

## 一、自动测试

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

## 八、结论

自动测试全部通过（123 项），两轮功能（核心业务逻辑 + 8 项交互改进）均已由测试覆盖，真实
用户代理实测核心旅程顺畅。真实模型质量、Windows 窗口体验与打包交付需在对应环境补做，限制
与未完成项已如上如实列出，未以自动测试结果替代。
