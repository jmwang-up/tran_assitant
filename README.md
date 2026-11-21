# Windows 英文阅读翻译助手

输入一句或一段英文，依次获得中文译文、相关语法和关键词汇，并支持针对当前句子继续追问。
面向学过英语但基础和语法知识已经生疏的个人用户。使用 Python + PySide6 开发 Windows 独立
桌面窗口。

## 功能

- 同一输入框接受单句、多句和多个段落，无须切换模式。
- 输出顺序固定为：中文译文 → 相关语法 → 关键词汇。
- 语法按句编号、可逐句展开；段落内相同含义的词汇合并出处，一词多义分开解释。
- 可针对当前句子继续追问，追问绑定所选原句与该句历史。
- 等待模型时窗口保持响应；翻译失败保留输入，解析失败保留译文并可单独重试。
- 旧任务与旧尝试的响应不会覆盖当前结果。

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

程序通过环境变量读取模型服务配置（OpenAI 兼容 Chat Completions 协议）：

| 环境变量 | 说明 | 必需 |
| --- | --- | --- |
| `TRANSLATION_ASSISTANT_BASE_URL` | 服务地址，例如 `https://api.example.com/v1` | 是 |
| `TRANSLATION_ASSISTANT_MODEL` | 模型名 | 是 |
| `TRANSLATION_ASSISTANT_API_KEY` | API 密钥 | 是 |
| `TRANSLATION_ASSISTANT_TIMEOUT` | 请求超时秒数，默认 30 | 否 |

缺少必需配置时程序仍可正常启动，提交时会提示缺少配置，不会自动切换到样例结果。

### 示例模式

未接入真实服务时可显式开启示例模式，使用固定样例演示阅读流程（界面标注“示例模式”）：

```bash
TRANSLATION_ASSISTANT_SAMPLE=1 python -m translation_assistant
```

## 运行

```bash
python -m translation_assistant
```

## 打包交付（Windows）

在 Windows 上使用 PyInstaller 打包为窗口化可执行程序：

```bash
python -m pip install pyinstaller
pyinstaller packaging/windows.spec
```

产物在 `dist/translation_assistant/` 目录，可在未安装 Python 的目标 Windows 环境直接启动。
打包配置见 [packaging/windows.spec](packaging/windows.spec)。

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
