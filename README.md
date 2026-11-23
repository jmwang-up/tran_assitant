# Windows 英文阅读翻译助手

输入一句或一段英文，获得中文译文；开启“语法讲解”后还会给出相关语法、关键词汇，并支持
针对当前句子继续追问。默认仅展示中文译文，需要语法、词汇或追问时在设置中打开“语法讲解”。
面向学过英语但基础和语法知识已经生疏的个人用户。使用 Python + PySide6 开发 Windows 独立
桌面窗口。

## 功能

- 同一输入框接受单句、多句和多个段落，无须切换模式。
- 默认输出中文译文；开启“语法讲解”后按“中文译文 → 相关语法 → 关键词汇”的顺序展示。
- 语法按句编号、可逐句展开；段落内相同含义的词汇合并出处，一词多义分开解释。
- 开启“语法讲解”后可针对当前句子继续追问，追问绑定所选原句与该句历史。
- 等待模型时窗口保持响应；翻译失败保留输入，解析失败保留译文并可单独重试。
- 旧任务与旧尝试的响应不会覆盖当前结果。
- 本机注册与登录，每个账号独立保存模型服务、外观、语法偏好、翻译记录和总结报告。
- 设置中的“历史记录”默认显示今天，可筛选日期、重看原文/译文/讲解，并手动删除。
- 按日、月、年或自选日期范围生成 AI 学习报告，长内容分段处理，报告保存在当前账号下。

## 安装

需要 Python 3.12 及以上。

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

## 配置模型服务

启动后先注册或登录本机账号，再点击右上角“设置”。左侧按“模型服务 / 外观 / 语法讲解 / 历史记录 / 账号”分类切换。配置可折叠，高级参数默认收起。

模型服务的配置步骤（OpenAI 兼容协议）：

1. 在“模型服务”中添加服务并命名，填写该服务的地址和 Token（API 密钥）。
2. 点击“检测模型”，从返回列表选择支持文本对话的模型，点击“添加模型”。同一服务可添加多个模型。
3. 在已注册模型中选中一个，点击“设为当前使用”，再点击“保存”。

可以注册多个服务，每个服务分别保存 URL、Token、超时和模型列表。浏览服务或添加模型不会自动切换当前使用项；选择和编辑先保存在窗口草稿中，点击“保存”才生效，取消不修改原配置。

第一个注册的本机账号会继承一次旧版本配置，包括旧模型服务与阅读偏好；其他账号从空配置开始。旧版单服务配置仍可转换成模型注册表。删除当前服务或模型后不会自动启用其他服务，需要重新选用一个模型。

检测使用模型列表接口，不发送翻译或聊天请求。获取列表成功表示连接和列表接口可用，不代表列表中所有模型都支持翻译；部分服务可能不提供该接口。

| 配置项 | 说明 | 必需 |
| --- | --- | --- |
| 服务地址 | 例如 `https://api.example.com/v1` | 是 |
| 模型 | 检测后可注册多个，明确选用其中一个；旧配置自动沿用 | 当前使用时必需 |
| API 密钥 | 访问密钥 | 是 |
| 超时 | 请求超时秒数，默认 30 | 否 |

配置保存在本机，下次启动自动沿用。尚未选用可用模型时程序仍可正常启动，提交时会提示先配置并选用模型，
不会自动切换到样例结果。

设置中的“外观”提供系统字体选择及字号（小 / 中 / 大 / 特大），保存后立即生效并自动记忆；
没有配置模型时也可以保存外观偏好。“语法讲解”同样在设置中开关，未接入模型时保留偏好并在配置后生效。开启语法讲解
后，当前已翻译的结果会立即补做解析（无需重新粘贴），输出包含语法讲解、关键词汇与追问；
关闭时仅展示中文译文（语法讲解、关键词汇与追问都需要开启语法讲解）。

## 运行

```bash
python -m translation_assistant
```

首次使用切换到“注册”，填写用户名和至少 8 个字符的密码；注册成功后进入阅读窗口。
以后启动需要登录。在“设置 → 账号”中退出登录并切换账号。退出时停止接收旧任务结果，
其他账号不会看到先前账号的输入、配置、历史或报告。本机账号不提供跨设备同步或找回密码。

## 历史记录与智能总结

在“设置 → 历史记录”查看今天的翻译，可切换本月、今年、全部或自选日期。选择记录后查看完整
原文、中文译文与已有语法词汇。仅成功并通过校验的正式译文自动保存，语法成功后补入同一条记录；
预览、失败和已停止等待的迟到结果不会保存。现有版本升级前的翻译没有记录，无法补回。

记录没有自动到期时间。可以多选删除，也可以删除当前日期范围；执行前确认数量。
这些操作立即生效，不受设置窗口“取消”按钮影响。删除原始记录会保留已生成的报告，
报告可在“总结报告”子页签中单独查看、复制和删除。

点击“智能总结”，选择某日、某月、某年或自选起止日期，核对条目数量及当前模型，确认后生成报告。
总结使用**已经保存并选用的模型**；设置草稿中的新模型需要先保存。所选记录的原文、译文和已有讲解会
发送至该模型服务，因此会按服务商规则产生调用费用。长范围分段归纳后合并，不静默丢弃超出单次容量的记录。
生成期间显示分段状态和耗时，可停止生成或关闭窗口；已发出的请求可能仍在服务端完成，停止后不继续后续请求，
也不保存迟到报告。模型错误不自动重试，成功报告自动保存在当前账号的“总结报告”中。

报告关注阅读主题、关键语法、词汇和复习建议。AI 可能出错，报告不表示用户已经掌握相关知识。

## 本机数据位置

数据保存在 Qt 的 `AppLocalDataLocation` 下的 `local-accounts/` 目录，Windows 通常为
`%LOCALAPPDATA%\translation-assistant\local-accounts\`，Linux 通常为
`~/.local/share/translation-assistant/local-accounts/`：

```text
accounts.sqlite3                     本机账号、随机盐和密码派生摘要
users/<账号UUID>/settings.ini         当前用户全部设置及模型凭据
users/<账号UUID>/history.sqlite3      当前用户翻译记录和总结报告
```

密码不以明文保存，使用每账号随机盐及 PBKDF2-HMAC-SHA256 派生摘要。本机账号实现应用内数据隔离；
配置和记录文件未做磁盘加密。备份需要复制整个 `local-accounts/`，不应将这些用户文件提交到 Git。

## 窗口与等待反馈

- 左侧输入英文，右侧切换“中文译文 / 语法讲解”；拖动中间分隔条可调整宽度。
- 译文与讲解分别滚动阅读；关键词汇、逐句展开和追问位于讲解页。
- 粘贴即译，也可点“翻译”或按 `Ctrl+Enter`；“清空”同时清除输入和当前结果。
- 翻译期间显示动态忙碌指示和已用时间。服务支持流式响应时，中文译文会随着返回内容逐步出现；完整回复通过校验后，“复制译文”按钮可用。
- 开启语法后，先显示译文，再显示“正在讲解语法”的阶段反馈。
- “停止等待”会停止接收本次结果；已发出的网络请求可能仍在远端继续。迟到的结果不会覆盖后续任务。

模型接口使用 Chat Completions 的 `stream: true`；同时兼容忽略流式参数、返回普通 JSON 的服务。若服务拒绝流式请求，会显示错误，不会自动重复请求。流式接收改善首次内容出现的时机，不保证缩短模型自身的首字等待时间。

## 打包交付（Windows）

Windows x64 便携版完整 ZIP：`dist/translation_assistant-windows-x64.zip`，旁边的 `.zip.sha256` 为校验文件。2026-11-23 已在 Windows 11 原生构建并验证解压后的程序能打开登录窗口、正常退出。

使用时把 ZIP **完整解压**，双击文件夹中的 `translation_assistant.exe`，无需安装 Python；保留同目录的 `_internal`。首次启动注册或登录本机账号，再到设置中配置模型服务。更新程序可替换程序目录，用户数据仍保存在 Windows 用户目录。

重新构建需要 Windows Python 3.12 x64。在 PowerShell 执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_windows.ps1
# 或明确指定已安装的 Python：
powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_windows.ps1 -Python "C:\path\to\python.exe"
```

脚本创建临时独立环境，安装固定版本的构建依赖，生成窗口化 onedir 程序，检查 x64 PE、Qt、SQLite 和 OpenSSL 运行时，再压缩完整目录。只归档 EXE 和 `_internal` 及说明，不归档源码工作区和用户数据。产物为 `dist/translation_assistant-windows-x64.zip` 及 SHA-256 文件。

打包配置见 [windows.spec](packaging/windows.spec)，运行时检查与归档见 [create_portable_zip.py](packaging/create_portable_zip.py)。可使用 Windows Python 对解压产物做启动验证：

```powershell
python .\packaging\smoke_windows.py C:\path\to\translation_assistant\translation_assistant.exe
```

验证会短暂打开本机登录窗口并正常关闭，不注册测试账号；程序首次运行时会按正常逻辑在当前用户目录创建空账号数据库。它会移除开发 Python/Qt 搜索路径，并从无关工作目录启动，以检查便携运行。真实模型调用和其他 Windows 版本仍需实际使用验证。

## 测试

无显示环境（如 Linux CI）可设置 `QT_QPA_PLATFORM=offscreen`：

```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

## 项目结构

```text
src/translation_assistant/
    domain.py            业务数据类型
    errors.py            业务异常
    validation.py        原文匹配、编号、引用与结构校验、词汇合并
    prompts.py           翻译、解析、追问的系统提示
    model_client.py      ModelClient 契约与 HTTP/示例适配器
    settings.py          模型服务配置读取与检查
    accounts.py          本机注册、身份校验及独立配置
    history_store.py     翻译记录、语法及总结报告持久化
    summary_service.py   大模型分段总结与报告合并
    user_session.py      单用户会话、切换账号与记录装配
    analysis_service.py  两阶段业务调用与追问上下文组织
    ui/
        main_window.py   主窗口
        result_view.py   结果阅读视图
        task_runner.py   后台任务协调器
    __main__.py          桌面启动入口
tests/                   测试与夹具
docs/                    设计文档与执行规格
```

## 文档

- [设计方案](docs/design.md)
- [执行规格](docs/spec.md)
- [迭代记录](docs/iterations.md)
- [账号、记录与总结执行计划](docs/superpowers/plans/2026-11-23-local-accounts-history-summary.md)
