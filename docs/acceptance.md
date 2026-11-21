# 验收记录

更新日期：2026-11-21。对应 [spec.md](spec.md) 第 10 节验收样例与第 11 节完成定义。

本记录分别列出自动测试、真实模型质量、窗口体验与打包结果，不用其中一种证据替代另一种。

## 一、自动测试

环境：Python 3.12.3，PySide6 6.12.0，pytest 9.2.0，pytest-qt 4.5.0，Linux（WSL2）无显示
环境，`QT_QPA_PLATFORM=offscreen`。

命令：`python -m pytest -q`

| 测试文件 | 覆盖内容 | 结果 |
| --- | --- | --- |
| `tests/test_validation.py` | 原文匹配、编号、引用校验、词汇合并、渲染 | 23 通过 |
| `tests/test_analysis_service.py` | 翻译/解析/追问请求组织、JSON 解码、错误传播 | 9 通过 |
| `tests/test_window.py` | 输入提交、三部分顺序、逐句展开、选句、重试、纯文本展示 | 11 通过 |
| `tests/test_task_runner.py` | 状态转移、重试、响应隔离、关闭窗口收尾 | 12 通过 |
| `tests/test_follow_up.py` | 追问展示、空白拒绝、按句历史、切换清空 | 7 通过 |
| `tests/test_settings.py` | 配置读取、必需项检查 | 6 通过 |
| `tests/test_model_client.py` | 请求格式、超时、认证/限流/连接/无效返回转换 | 9 通过 |
| `tests/test_sample_client.py` | 示例模式单句/同段多句/多段落翻译与全流程 | 4 通过 |

合计 **81 通过，0 失败**。

## 二、验收样例状态（spec 第 10 节）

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
| A11 | 样例模式与无配置 | `test_model_client`、`test_settings`、`test_sample_client`、offscreen 冒烟 | 自动测试通过；样例模式覆盖单句/同段多句/多段落翻译与全流程 |
| A12 | Windows 缩放、调整窗口、复制、关闭 | 无显示环境无法执行 | **待办：需 Windows 环境** |

## 三、真实模型质量

**待办。** 需要用户提供可用的模型服务配置（`TRANSLATION_ASSISTANT_BASE_URL`、
`TRANSLATION_ASSISTANT_MODEL`、`TRANSLATION_ASSISTANT_API_KEY`）后，单独进行真实翻译、
解析与追问验证，记录输入样例、实际模型、成功阶段与可理解的失败信息。当前仅有测试适配器
（假传输）验证协议映射，不能替代真实服务验收。

## 四、窗口体验

**部分待办。**

- 已验证（offscreen 冒烟）：窗口可启动；四区顺序为译文→语法→词汇→追问；示例模式端到端
  走通翻译与解析；未配置模式提交后如实提示“尚未配置模型服务”。
- 待办（需 Windows 真实显示环境）：100%、150%、200% 系统缩放下文字与按钮可访问；窗口
  调整大小后布局正常；正文可选择复制；关闭等待中的窗口时线程安全收尾。

## 五、打包与交付

**待办（需 Windows 环境）。**

- 已创建 `packaging/windows.spec`（PyInstaller 窗口化打包配置，含包隐藏导入）。
- 待办：在 Windows 创建虚拟环境，`python -m pip install -e ".[dev]"` 后 `python -m pytest -q`
  要求退出码为 0；执行 `pyinstaller packaging/windows.spec` 打包并记录产物路径；在未安装
  Python 的目标 Windows 环境启动检查主要流程。

## 六、结论

自动测试全部通过，核心业务逻辑（校验、服务、窗口、任务协调、追问、配置、协议映射）已由
测试覆盖。真实模型质量、Windows 窗口体验与打包交付需在对应环境补做，限制与未完成项已如上
如实列出，未以自动测试结果替代。
