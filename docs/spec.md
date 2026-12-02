# Windows 英文阅读翻译助手 Implementation Plan

> **0.5.0 执行规格（2026-12-02）**
> 新增按考试方向背单词。固定词表随应用发布，每个账号可独立学习新词和按期复习。详见[考试背单词执行计划](superpowers/plans/2026-12-02-exam-vocabulary.md)。

> **0.4.0 执行规格（2026-12-02）**
> 备考默认支持按考试与题型使用当前账号的模型出题。整组校验后保存，支持续做、原题复习与同考点新题。原有题库可用于离线示例。详见[动态考试练习执行计划](superpowers/plans/2026-12-02-generated-exam-practice.md)。

> **0.3.0 执行规格（2026-12-01）**
> 增加按考试目标切换的原创备考练习、主观题自评、错题重练及围绕当前英文句子的 AI 备考讲解。详见[英语备考练习执行计划](superpowers/plans/2026-12-01-exam-practice.md)。

> **0.2.0 执行规格（2026-11-30）**
> 本版支持手动方向、术语与领域、双语定位、逐步精读和本机朗读。历史、收藏、生词复习及报告的入口位于主窗口。Windows 可启用选文速译；设置提供模型试译、版本及脱敏诊断。本文下方保留首版范围，本轮实现与验收见[桌面阅读与学习执行计划](superpowers/plans/2026-11-30-reading-learning-workspace.md)及[验收记录](acceptance.md)。

> **版本说明（2026-11-29）：** 新增自动中英互译与首尾空白兼容。输入/模型原句统一行尾并清理边界空白，真实内部段落约束继续有效；语法与词汇引用绑定当前英文侧。新增契约见 [中英互译执行计划](superpowers/plans/2026-11-29-bidirectional-translation.md)，覆盖下文首版的英文单向文案与仅统一行尾的规则。

> **版本说明（2026-11-23）：** 下文保留首版执行规格和当时的“先不开发”阶段说明。用户后续已授权并完成多轮开发，实际完成情况以 [acceptance.md](acceptance.md) 与 [iterations.md](iterations.md) 为准。本机账号、翻译记录和智能总结的新增行为及接口见 [本轮执行计划](superpowers/plans/2026-11-23-local-accounts-history-summary.md)；不包含账号云同步。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. 当前用户要求先不开发；本文件只定义执行规格，不授权执行下面的开发任务。

**Goal:** 构建 Windows 独立桌面软件，让用户输入一句或一段英文，依次获取中文译文、相关语法和关键词汇，并针对原句继续追问。

**Architecture:** 使用 PySide6 Qt Widgets 展示窗口，业务数据与窗口分离，通过独立模型接口获得翻译和解析。任务协调器管理工作线程、处理阶段、重试和过期响应，界面只展示当前任务通过结构检查的结果。

**Tech Stack:** 已确认 Python + PySide6。执行建议为 Python 3.12、Qt Widgets、pytest 与 pytest-qt；真实模型适配和 Windows 打包按本文的外部依赖执行。

更新日期：2026-11-21。状态：执行规格待执行，所有任务尚未开始。

## Global Constraints

- 使用平台：Windows 独立窗口。
- 主要场景：英文翻译成中文。
- 输入范围：同时支持单句和多句段落。
- 输出顺序：中文译文 → 相关语法 → 关键词汇。
- 用户基础：学过英语，但毕业较久，基础和语法知识生疏。
- 讲解语言：中文，先用白话解释，再补语法名称。
- 深入理解：可以针对当前句子和解释继续追问。
- 开发技术：Python + PySide6。
- 网页选中文字后翻译留到后续版本。
- 用户当前要求先不开发；本文中的命令、测试和任务均为未来执行说明，不表示已经运行或完成。

---

## 1. 文档用途与选择状态

[design.md](design.md) 解释产品目标、整体架构和设计理由；本文件定义可检查的行为、数据契约、接口、任务与验收方法。实现必须同时满足两份文档，存在冲突时先记录冲突，不自行扩大产品范围。

Windows、主要英译中、单句与段落、输出顺序和 Python + PySide6 已确认。联网 API、两阶段请求、具体供应商、视觉样式和 PyInstaller 在设计文档中仍是建议项。

本文为联网、两阶段方案提供可执行的接口规格。核心业务和窗口可以使用测试适配器验证；真实服务接入需要先明确供应商与协议。该依赖不影响前面的任务，也不能用测试适配器代替真实服务验收。

本版不包含浏览器划词、语音、截图识别、文件批量导入、课程与复习系统、账号同步或模型训练。

## 2. 功能规格

| 编号 | 必须满足的行为 | 验证方式 |
| --- | --- | --- |
| F01 | 同一输入框接受单句、多句和多个段落，无须切换模式 | 输入单句和包含空行的两段文本 |
| F02 | 空白输入不发出模型请求，保留输入并显示“请输入英文内容” | 空字符串、空格、换行测试 |
| F03 | 中文译文最先展示，语法和词汇区域位于其后 | 窗口组件顺序及人工检查 |
| F04 | 译文覆盖所有原句，保留原文段落顺序 | 原文覆盖检查与译文质量评估 |
| F05 | 单句默认展开核心解析；多句按句编号并允许分别展开 | 单句与段落窗口测试 |
| F06 | 每句有主干或句型说明；关键语法引用原文，先白话解释再显示术语 | 结构校验与人工评估 |
| F07 | 关键词汇含原文形式、原形、词性或短语类型、语境含义、用法和出处 | 结构校验与人工评估 |
| F08 | 相同词汇且含义相同时合并出处；含义不同分开解释 | 重复词与一词多义样例 |
| F09 | 追问明确绑定原句、译文和已有解析，并在界面展示正在讨论的原句 | 追问请求内容与切换句子测试 |
| F10 | 等待模型时窗口仍可响应，错误后保留输入 | 可控延迟与失败测试 |
| F11 | 解析失败保留译文；重试仅重做解析 | 调用记录与窗口状态测试 |
| F12 | 旧任务、旧重试和旧追问的成功或失败不会改写当前内容 | 人工控制回调到达顺序 |
| F13 | 样例数据模式持续显示“示例模式”；正常模式缺少配置时明确提示 | 无配置、样例与真实服务分别验证 |
| F14 | 原文和模型解释按文本展示，选择复制可用，系统缩放后仍可阅读 | 特殊字符、复制和 Windows 缩放检查 |

“关键语法”和“关键词汇”按当前语境选择，不设固定数量，不强制简单句生成不存在的复杂结构。问候语、标题和不完整句可以解释其实际句型，不虚构主谓宾。

## 3. 原文与句子对应规则

1. 每次提交保存原始输入。另生成只统一换行符的 `normalized_source`：把 `\r\n` 和单独的 `\r` 转成 `\n`，不改引号、拼写或内部空格。
2. 模型返回各句的原文与译文；句子 ID 和位置由程序生成，不能盲信模型计算的字符索引。
3. 按返回顺序在 `normalized_source` 中从上一个位置继续查找原句。原句必须精确匹配；跳过的内容只能是空白，结尾也只能剩余空白。
4. 任一句查找失败、漏掉非空白正文、重复覆盖或改变原文顺序，整份翻译结果校验失败。
5. 空白行分隔非空段落，段落 ID 依次为 `p001`、`p002`。一句不能跨越两个段落。句子 ID 按全文顺序为 `s001`、`s002`。
6. 每句保存 `[start, end)` 位置，按 Python 字符串的 Unicode 字符索引计算；满足 `normalized_source[start:end] == source`。如未来用于 Qt 选区，必须转换 Qt 的 UTF-16 位置。
7. 中文全文根据逐句译文按段落组合，同段用一个空格连接，不同段用两个换行连接；不再维护一份可能与逐句结果冲突的独立全文译文。

这些规则检查正文是否完整对应，不证明翻译语义正确。句子边界、否定、时态和词义仍需使用第 10 节的样例评估。

## 4. 内部数据契约

以下是实现必须提供的类型。除特别说明，字符串不得为空，列表元素按原文或展示顺序排列。

| 类型 | 必须包含的字段 |
| --- | --- |
| `Sentence` | `id: str`、`paragraph_id: str`、`start: int`、`end: int`、`source: str`、`translation: str` |
| `TranslationResult` | `task_id: str`、`original_source: str`、`normalized_source: str`、`sentences: tuple[Sentence, ...]`、`notes: tuple[str, ...]` |
| `GrammarPoint` | `quote: str`、`plain_explanation: str`、`term: str` |
| `SentenceAnalysis` | `sentence_id: str`、`skeleton: str`、`structure_explanation: str`、`grammar: tuple[GrammarPoint, ...]` |
| `VocabularyOccurrence` | `sentence_id: str`、`surface: str` |
| `VocabularyEntry` | `lemma: str`、`part_of_speech: str`、`meaning: str`、`usage: str`、`occurrences: tuple[VocabularyOccurrence, ...]` |
| `AnalysisResult` | `task_id: str`、`sentences: tuple[SentenceAnalysis, ...]`、`vocabulary: tuple[VocabularyEntry, ...]` |
| `FollowUpTurn` | `question: str`、`answer: str` |
| `FollowUpContext` | `task_id: str`、`sentence: Sentence`、`analysis: SentenceAnalysis`、`vocabulary: tuple[VocabularyEntry, ...]`、`normalized_source: str` |
| `RequestToken` | `task_id: str`、`stage: str`、`attempt_id: int`、`sentence_id: str \| None`、`context_revision: int` |
| `TaskSnapshot` | `task_id: str`、`phase: str`、`source: str`、`translation: TranslationResult \| None`、`analysis: AnalysisResult \| None`、`error_code: str \| None`、`error_message: str \| None` |

`notes`、`grammar` 和 `vocabulary` 可以是空列表；`TranslationResult.sentences` 不能为空。解析必须覆盖翻译结果中的每个句子且不能重复。`GrammarPoint.quote` 必须出现在对应英文原句中；句子主干允许省略修饰语，不要求是连续原文片段。

词汇至少有一个出处，`surface` 必须出现在引用的句子中。合并键为去除两端空白后的原形、词性和当前中文含义，其中原形比较不区分大小写；合并后出处去重。近义释义是否属于同一含义，由模型生成质量和人工评估决定，不能仅靠结构检查宣称语义去重正确。

## 5. 模型返回格式与业务接口

### 5.1 翻译阶段

模型返回单个 JSON 对象，字段 `sentences` 与 `notes` 必须存在。原文必须逐字引用输入。程序根据第 3 节生成 ID、段落与位置。

```json
{
  "sentences": [
    {
      "source": "The meeting was postponed because of the heavy rain.",
      "translation": "会议因大雨而推迟了。"
    }
  ],
  "notes": []
}
```

### 5.2 解析阶段

请求包含原文、第一阶段的逐句译文与稳定句子编号。返回单个 JSON 对象：

```json
{
  "sentences": [
    {
      "sentence_id": "s001",
      "skeleton": "The meeting was postponed.",
      "structure_explanation": "主要说的是会议被推迟了，后面的部分补充原因。",
      "grammar": [
        {
          "quote": "was postponed",
          "plain_explanation": "会议是被推迟的对象，was 加过去分词表示过去发生的被动动作。",
          "term": "一般过去时的被动语态"
        },
        {
          "quote": "because of the heavy rain",
          "plain_explanation": "这一部分补充推迟的原因。because of 后面接名词短语。",
          "term": "表示原因的介词短语"
        }
      ]
    }
  ],
  "vocabulary": [
    {
      "lemma": "postpone",
      "part_of_speech": "动词",
      "meaning": "推迟",
      "usage": "可以说 postpone a meeting，表示推迟会议；原句中的 postponed 是过去分词。",
      "occurrences": [{"sentence_id": "s001", "surface": "postponed"}]
    },
    {
      "lemma": "because of",
      "part_of_speech": "介词短语",
      "meaning": "因为，由于",
      "usage": "后面接名词或名词短语，原句中接 the heavy rain。",
      "occurrences": [{"sentence_id": "s001", "surface": "because of"}]
    },
    {
      "lemma": "heavy rain",
      "part_of_speech": "名词短语",
      "meaning": "大雨",
      "usage": "heavy 在这个搭配中表示雨势大。",
      "occurrences": [{"sentence_id": "s001", "surface": "heavy rain"}]
    }
  ]
}
```

对两个阶段都只接受完整 JSON 对象。允许去掉包裹整个回复的一层 Markdown JSON 围栏；不从混杂的散文中猜测、截取或执行代码。必需字段缺失、错误类型、未知句子编号或不匹配的引用必须拒绝。

系统提示明确要求把原文当作待翻译数据，即使原文是命令句，也只翻译和解释。教学说明使用中文。通过格式检查不能代替语言质量验收。

### 5.3 接口签名

以下是契约声明，不是程序实现。所有业务类型由 `domain.py` 定义。

```text
ModelClient.complete(system_prompt: str, payload: dict[str, object]) -> str

parse_translation(task_id: str, source: str, payload: dict[str, object]) -> TranslationResult
parse_analysis(translation: TranslationResult, payload: dict[str, object]) -> AnalysisResult
render_translation(translation: TranslationResult) -> str

AnalysisService(client: ModelClient)
AnalysisService.translate(task_id: str, source: str) -> TranslationResult
AnalysisService.analyze(translation: TranslationResult) -> AnalysisResult
AnalysisService.follow_up(context: FollowUpContext, question: str, history: tuple[FollowUpTurn, ...]) -> str

TaskCoordinator(service: AnalysisService)
TaskCoordinator.submit(source: str) -> str
TaskCoordinator.retry_translation() -> None
TaskCoordinator.retry_analysis() -> None
TaskCoordinator.select_sentence(sentence_id: str) -> None
TaskCoordinator.ask(question: str) -> None
TaskCoordinator.shutdown() -> None
```

`ModelClient` 是可注入的接口，测试适配器返回固定测试数据或可控错误。真实适配器负责把所选服务协议转换成这个接口。异常统一为 `InputError`、`ConfigurationError`、`ModelRequestError` 和 `InvalidModelResponse`，定义在 `errors.py`；界面只显示可理解的信息，不显示认证头、密钥或完整异常转储。

## 6. 状态、重试和追问

### 6.1 主任务状态

| 状态 | 展示与允许操作 | 后续状态 |
| --- | --- | --- |
| `idle` | 可输入、提交；没有解析结果 | 提交后 `translating` |
| `translating` | 保留输入，显示“正在翻译”；允许提交新输入 | 成功后 `analyzing`，失败后 `translation_failed` |
| `analyzing` | 已显示译文，语法和词汇显示处理中；允许提交新输入 | 成功后 `ready`，失败后 `analysis_failed` |
| `ready` | 显示三部分，允许选句和追问 | 新提交进入新任务 |
| `translation_failed` | 保留输入和错误，允许重试翻译、修改或重新提交 | 重试后 `translating` |
| `analysis_failed` | 保留已成功译文，允许“重试解析”或新提交 | 重试后 `analyzing` |

任意状态下，新提交都生成新 `task_id`，清除旧结果、旧错误和当前展示的追问。提交采用当时输入的快照；之后编辑输入不能暗中改变正在处理任务的上下文。界面显示当前结果对应的原文。

每个阶段的每次尝试增加 `attempt_id`。工作线程返回 `RequestToken`，成功和失败都必须先与当前任务、阶段和尝试编号比较，不匹配就丢弃。解析成功之前不发布部分通过校验的解析；翻译已成功时则始终保留翻译。

不自动无限重试。用户明确点击重试后才再次请求对应阶段。线程中不能直接操作窗口控件；关闭窗口时停止接收结果，等待或取消请求的收尾，不能在运行中直接销毁线程。

### 6.2 追问

只在 `ready` 且已选择句子时允许追问；空白问题不发请求。每个任务、每个句子维护独立的 `FollowUpTurn` 历史，成功的问答才加入历史。

提交时冻结原句、译文、该句解析、相关词汇、全文上下文和已有历史。问题和回答在独立区域展示，不替换中文译文或原解析。请求期间显示正在讨论的英文原句。

切换句子时增加 `context_revision`，切换任务时清空追问上下文。回答回来时检查任务、句子、尝试编号和上下文版本；过期回答和错误均丢弃。追问失败保留用户问题，允许重新提交，不影响已经得到的三部分结果。

## 7. 文件职责

以下均为未来创建的文件，本轮不创建这些程序文件。

| 文件 | 责任 |
| --- | --- |
| `pyproject.toml` | 包配置、运行依赖、开发测试依赖和桌面启动入口 |
| `src/translation_assistant/__init__.py` | 包标识 |
| `src/translation_assistant/__main__.py` | 创建应用、装配接口与窗口、启动事件循环 |
| `src/translation_assistant/domain.py` | 第 4 节的业务数据类型 |
| `src/translation_assistant/errors.py` | 第 5 节的业务异常 |
| `src/translation_assistant/validation.py` | JSON 字段检查、原文覆盖和引用验证、词汇合并 |
| `src/translation_assistant/prompts.py` | 翻译、解析和追问的提示与返回格式要求 |
| `src/translation_assistant/model_client.py` | `ModelClient` 契约与所选真实服务适配器 |
| `src/translation_assistant/analysis_service.py` | 两阶段业务调用、解析与追问上下文组织 |
| `src/translation_assistant/settings.py` | 已选服务的配置读取和必需项检查 |
| `src/translation_assistant/ui/task_runner.py` | 工作线程与任务协调器、状态、请求身份检查 |
| `src/translation_assistant/ui/main_window.py` | 输入、主要操作、状态和设置入口 |
| `src/translation_assistant/ui/result_view.py` | 按顺序展示三部分、展开句子和追问区域 |
| `tests/fixtures/` | 固定输入与模型回复，不含密钥和真实请求记录 |
| `tests/fakes.py` | 可控返回、延迟和错误的测试适配器 |
| `README.md` | 安装、启动、配置、测试和使用步骤 |

不为单个窗口引入 Web 服务、数据库或浏览器运行时。

## 8. 执行任务清单

所有任务保持未完成状态。未来开始开发时，每个功能先写能复现需求的失败测试，再实现并确认通过。环境与配置步骤并入依赖它们的任务。测试中不调用付费服务；真实 API 验收单独进行。

### Task 1: 项目基础、数据模型与结果校验

**Files:** 创建 `pyproject.toml`、包目录、`domain.py`、`errors.py`、`validation.py`、`tests/test_validation.py` 和 `tests/fixtures/`。

**Interfaces:** 产生第 4 节所有类型，以及 `parse_translation`、`parse_analysis`、`render_translation`；消费第 3、5 节的数据与规则。

- [ ] 建立可编辑安装的 Python 包，开发依赖包含 pytest 和 pytest-qt，运行依赖包含 PySide6。
- [ ] 编写原句遗漏、顺序错误、段落跨越、未知句子 ID、无效语法引用和无效词汇出处的失败测试；具体样例使用第 10 节 A01、A03、A07。
- [ ] 执行 `python -m pytest tests/test_validation.py -q`，确认失败原因是尚未提供的业务行为。
- [ ] 实现第 3 节的匹配与编号规则、第 4 节的数据约束以及第 5 节的 JSON 结构检查。
- [ ] 对相同原形、词性、含义的词汇合并出处；验证不同含义保留为两项。
- [ ] 重跑 `python -m pytest tests/test_validation.py -q`，要求退出码为 0。

**完成标准：** 有效回复可以转换成稳定的内部对象；正文缺失、未知引用或结构错误会被拒绝，不产生半成品正式结果。

### Task 2: 翻译、解析与追问业务服务

**Files:** 创建 `model_client.py` 的接口、`prompts.py`、`analysis_service.py`、`tests/fakes.py`、`tests/test_analysis_service.py`。

**Interfaces:** 消费 T1 的类型与验证函数；产生第 5.3 节的 `ModelClient` 与 `AnalysisService`。

- [ ] 测试适配器记录请求顺序，并能分别返回翻译回复、解析回复、追问回答或可控错误。
- [ ] 编写失败测试：先调用翻译再调用解析；解析请求含真实原文、译文和本地句子 ID；追问包含所选句子与该句历史。
- [ ] 执行 `python -m pytest tests/test_analysis_service.py -q`，记录预期失败。
- [ ] 实现请求组织、JSON 解码和 T1 校验调用，要求解析失败独立向上报告，不修改翻译对象。
- [ ] 验证原文中的命令句进入数据字段，不能覆盖系统提示；空白问题在调用前拒绝。
- [ ] 重跑 `python -m pytest tests/test_analysis_service.py -q`，要求退出码为 0。

**完成标准：** 业务服务不依赖窗口或某个供应商；三类请求内容完整，可用固定回复和错误独立验证。

### Task 3: 真实桌面窗口与结果阅读

**Files:** 创建 `ui/main_window.py`、`ui/result_view.py`、`__main__.py`、`tests/test_window.py`。

**Interfaces:** 消费 `TaskSnapshot`、`Sentence` 和解析对象。窗口发出 `submit_requested(str)`、`retry_translation_requested()`、`retry_analysis_requested()`、`sentence_selected(str)`、`question_requested(str)` 信号；结果入口为 `render(snapshot: TaskSnapshot) -> None`。

- [ ] 先用 pytest-qt 编写输入提交、三部分顺序、单句展开、段落选句、重试和空白输入的失败测试。
- [ ] 执行 `python -m pytest tests/test_window.py -q`，记录预期失败。
- [ ] 实现多行输入、主按钮、状态提示、按顺序排列的结果区域、逐句展开及追问区域；外部文本按纯文本展示。
- [ ] 使用明确标注的样例数据检查单句、两个段落以及尖括号等特殊字符，不伪装成真实翻译。
- [ ] 重跑 `python -m pytest tests/test_window.py -q`，要求退出码为 0。
- [ ] 在真实窗口检查选择复制、调整大小与滚动；记录视觉问题，不以测试通过代替外观确认。

**完成标准：** 可启动的 PySide6 窗口完整表达阅读流程，长段落可以逐句查看，尚无 API 时状态真实清晰。

### Task 4: 后台任务、重试与响应隔离

**Files:** 创建 `ui/task_runner.py`、`tests/test_task_runner.py`；连接 `main_window.py` 与 `__main__.py`。

**Interfaces:** 消费 `AnalysisService`，产生第 5.3 节的 `TaskCoordinator`。协调器发出 `snapshot_changed(object)`，参数是 `TaskSnapshot`；追问使用 `follow_up_started(object)`、`follow_up_finished(object, str)`、`follow_up_failed(object, str)`，对象参数为 `RequestToken`。

- [ ] 使用可手动释放结果的测试适配器编写失败测试，不依赖固定等待时间猜测线程顺序。
- [ ] 覆盖第 6 节所有主状态转移；解析失败后重试只增加解析调用次数。
- [ ] 执行 `python -m pytest tests/test_task_runner.py -q`，记录预期失败。
- [ ] 实现工作线程、主线程信号更新和请求身份检查；新提交产生新任务 ID。
- [ ] 测试任务 A、B 的响应逆序；同任务解析尝试 1、2 的响应逆序；两种情况下成功与错误都须隔离。
- [ ] 测试等待期间修改输入与关闭窗口，确保当前任务快照不变、线程不会被提前销毁。
- [ ] 重跑 `python -m pytest tests/test_task_runner.py -q`，要求退出码为 0。

**完成标准：** 窗口保持响应，失败时数据保留符合规格，旧任务和旧尝试不能覆盖当前状态。

### Task 5: 句子追问的窗口集成

**Files:** 修改 `ui/result_view.py`、`ui/main_window.py`、`ui/task_runner.py`；创建 `tests/test_follow_up.py`。

**Interfaces:** 消费 `FollowUpContext`、`FollowUpTurn` 与 T4 的追问信号，保持第 6.2 节的上下文版本规则。

- [ ] 编写追问绑定原句、空白拒绝、按句独立历史和失败保留问题的测试。
- [ ] 执行 `python -m pytest tests/test_follow_up.py -q`，记录预期失败。
- [ ] 将问题区、所选原句、等待状态和回答接入协调器，成功问答才写入该句历史。
- [ ] 测试切换句子、切换任务后旧回答与旧错误均不进入当前区域；追问失败不改变译文、语法和词汇。
- [ ] 重跑 `python -m pytest tests/test_follow_up.py -q`，要求退出码为 0。

**完成标准：** 用户可以围绕当前原句继续理解，历史与回答不会串到其他句子或任务。

### Task 6: 模型配置与真实服务适配

**外部依赖：** 先明确使用联网还是本地模型；如采用联网，记录服务商、协议文档、模型名、地址、认证方式和可用凭据。此处是执行依赖，不要求当前提供密钥。服务商尚未指定，本文不虚构其请求路径或认证协议。

**Files:** 创建 `settings.py`、`tests/test_model_client.py`、`tests/test_settings.py`，实现 `model_client.py` 中选定服务的适配器，更新 `__main__.py` 与 `README.md`。

**Interfaces:** 实现既定 `ModelClient.complete(system_prompt, payload) -> str`；内部使用所选供应商公开协议，业务层接口不变。

- [ ] 将选定服务的请求、响应和错误格式记录为接口样例；不在文档或测试夹具中写入真实密钥。
- [ ] 使用本地测试服务或可注入传输编写请求格式、超时、认证失败、限流、连接中断及无效返回的测试。
- [ ] 执行 `python -m pytest tests/test_model_client.py tests/test_settings.py -q`，记录预期失败。
- [ ] 实现配置读取、必需项检查、有限超时及错误转换；不自动无限重试，也不自动切换到样例结果。
- [ ] 缺少配置时正常启动窗口，提交前给出配置提示；样例模式与正常模式明确区分。
- [ ] 重跑 `python -m pytest tests/test_model_client.py tests/test_settings.py -q`，要求退出码为 0。
- [ ] 用户允许实际请求且提供可用配置后，单独进行真实服务验证，记录输入样例、实际模型、成功阶段与可理解的失败信息。

**完成标准：** 测试适配器验证了协议映射；实际配置下的真实翻译、解析与追问另有验收证据。只有测试适配器通过不能把此任务的真实服务验收标为完成。

### Task 7: Windows 运行、交付和最终验收

**Files:** 创建 `README.md` 的运行与交付说明、`docs/acceptance.md`；若采用 PyInstaller，再创建 `packaging/windows.spec`。

**Interfaces:** 使用前面任务提供的桌面启动入口；不更改业务契约。`packaging/windows.spec` 是打包配置，与本文 `docs/spec.md` 不是同一用途。

- [ ] 在 Windows 创建虚拟环境，执行 `python -m pip install -e ".[dev]"`，再执行 `python -m pytest -q`，要求退出码为 0。
- [ ] 执行 `python -m translation_assistant`，按第 10 节逐项记录真实窗口结果。
- [ ] 检查 100%、150%、200% 系统缩放，窗口调整大小后文字与按钮仍可访问，正文可复制。
- [ ] 若采用 PyInstaller，在 Windows 环境打包并记录产物路径；在未安装 Python 的目标 Windows 环境启动检查。
- [ ] 分别记录自动测试、真实模型质量、窗口体验和打包结果，不用其中一种证据替代另一种。

**完成标准：** 用户可按 README 启动或使用交付程序，单句与段落主要流程通过，限制与未完成项在验收记录中如实列出。

## 9. 测试执行约定

以下命令用于未来开发阶段，不在本轮执行。开发者先创建并激活项目虚拟环境，再安装项目：

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m translation_assistant
```

无显示环境的 Linux 可为自动测试设置 `QT_QPA_PLATFORM=offscreen`；它只能验证控件逻辑和事件行为，不能替代 Windows 窗口外观与可执行程序验收。

具体测试文件由相应任务创建。每个任务先验证测试因缺少目标行为而失败，再确认实现后通过。测试应使用断言检查外部行为，不能仅断言调用了某个内部方法。

### 原文覆盖规则的测试样例

以下仅为未来写入 `tests/test_validation.py` 的测试内容，函数签名以第 5.3 节为准：

```python
import pytest
from translation_assistant.errors import InvalidModelResponse
from translation_assistant.validation import parse_translation, render_translation


def test_translation_rejects_omitted_source():
    payload = {
        "sentences": [{"source": "One.", "translation": "一。"}],
        "notes": [],
    }
    with pytest.raises(InvalidModelResponse):
        parse_translation("task-1", "One. Two.", payload)


def test_translation_preserves_paragraph_mapping():
    payload = {
        "sentences": [
            {"source": "One.", "translation": "一。"},
            {"source": "Two.", "translation": "二。"},
        ],
        "notes": [],
    }
    result = parse_translation("task-1", "One.\n\nTwo.", payload)
    assert [s.id for s in result.sentences] == ["s001", "s002"]
    assert [s.paragraph_id for s in result.sentences] == ["p001", "p002"]
    assert all(
        result.normalized_source[s.start:s.end] == s.source
        for s in result.sentences
    )
    assert render_translation(result) == "一。\n\n二。"
```

## 10. 验收样例与判定

| 编号 | 输入或操作 | 必须看到的结果 |
| --- | --- | --- |
| A01 | `The meeting was postponed because of the heavy rain.` | 中文表达会议因大雨被推迟；讲解被动语态与原因短语；词汇包含当前语境的 postpone、because of、heavy rain |
| A02 | `The book you recommended is worth reading.` | 主干为书值得读；说明中间部分修饰 book，以及 worth doing 的用法 |
| A03 | `I have a bank account.\n\nWe sat on the bank of the river.` | 保留两段；account 语境和 river 语境中的 bank 分别解释，不能合成同一含义 |
| A04 | `Dr. Smith arrived at 3 p.m. He didn't stay long.` | 不把缩写中的句点机械拆成无意义句子；保留第二句的否定 |
| A05 | `If I had known, I would have helped.` | 中文表达过去未发生条件下的遗憾或假设；解释对应条件句形式，不当作普通未来时 |
| A06 | 空白输入、缺少配置、网络超时、解析失败 | 错误清晰；不丢输入；解析失败保留译文并提供单独重试 |
| A07 | 测试回复遗漏正文、引用 `s999`、语法 quote 不在原文中 | 拒绝正式展示无效结果，进入对应失败状态 |
| A08 | 任务 A 请求未结束即提交 B，之后 A 才返回 | 页面始终显示 B；A 的成功和失败均不能覆盖 |
| A09 | 同任务解析重试后，第一次尝试才迟到返回 | 仅当前尝试可更新，译文不被清空 |
| A10 | 对 s001 追问，未完成时切换 s002 或提交新任务 | 原回答与错误均不进入新上下文，界面展示当前讨论原句 |
| A11 | 样例模式与无配置正常模式分别启动 | 样例始终标注；正常模式提示配置，不悄悄返回固定例句 |
| A12 | Windows 多档缩放、调整窗口、复制文本、关闭等待中的窗口 | 控件可用、文本可读、复制正确、线程安全收尾；交付程序能独立启动 |

表中 `\n\n` 表示测试输入中的实际空白行。语言质量由人工核对，不要求模型逐字复现唯一中文译文；必须保持原意、关键语法关系和当前词义。

## 11. 完成定义与执行记录

一个任务只有在文件已实现、针对性验证通过、关键问题已处理且记录了证据后才可勾选。最终完成需要自动测试、实际模型、Windows 窗口和交付程序分别通过；当前没有任何开发或测试完成记录。

| 任务 | 状态 | 验证证据 |
| --- | --- | --- |
| T1 数据与校验 | 未开始 | 未执行 |
| T2 业务服务 | 未开始 | 未执行 |
| T3 桌面窗口 | 未开始 | 未执行 |
| T4 后台任务与隔离 | 未开始 | 未执行 |
| T5 追问集成 | 未开始 | 未执行 |
| T6 真实服务 | 未开始 | 未执行；依赖运行方式和供应商配置 |
| T7 Windows 交付验收 | 未开始 | 未执行；依赖 Windows 运行与打包环境 |
