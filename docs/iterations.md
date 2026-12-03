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

## 2026-11-23：模型直接启用、保存检测列表与应用图标（第八轮）

**用户反馈：** 默认窗口图标观感不好；选择检测结果后“设为当前使用”始终不可用，翻译服务无法启用；重开设置总要重新检测。

**诊断：** 离线真实 Qt 控件复现：候选框已选中，但启用按钮只读取下方注册列表；检测目录和候选选择只存在窗口草稿，保存时未序列化。此前测试总是先添加再启用，未覆盖用户实际选择后直接启用的路径。

**实际改动：**

- 候选模型可直接“设为当前使用”，验证通过后同时加入注册列表并激活；点击保存后更新前端状态和实际翻译客户端。
- 上下两个模型列表同步所选项，最后一次选择生效，防止启用注册列表残留的旧选中项。已经激活时按钮明确显示“当前正在使用”。
- 按服务保存检测目录和待选模型，重开设置或程序后直接沿用，不自动请求检测。新字段仍兼容版本 1 的旧注册表；删除当前项不自动启用其他模型。
- 更改 URL 或 Token 时清空检测缓存和待选项，保留已注册模型与激活项；空缓存提示首次检测，不误报已载入。保存与取消、写盘失败回滚及过期回调隔离规则保持有效。
- 新增蓝色书本图标，Qt 窗口、任务栏和 Windows EXE 共用七种尺寸 ICO；源 SVG、ICO、包数据及冻结资源同时归档。
- 新增本地 HTTP 完整流程测试，真实执行 GET 模型列表和 POST 翻译：先启用 beta 并收到译文，重开设置后直接启用 alpha 再收到译文，整个过程只检测一次。

**验证：** Linux 与原生 Windows 全量各 **425 passed，退出码 0**（新增 31 项）；Windows 测试使用独立注册表命名空间及测试进程字体，未读取真实凭据。图标多尺寸与冻结资源检查通过，EXE 内七张图像与源 ICO 完全一致。最终下载 ZIP 解压后实际显示本机登录窗口，窗口图标非空，关闭退出码 0。独立审查未发现阻断问题；`git diff --check` 通过。

**示例截图：** `work/screenshots/settings-direct-model-use.png`、`settings-saved-models.png`、`application-icon.png`，均为示例配置。

**Windows 修复包：** `C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261123-fix1.zip`，旧包保留。项目 `dist/translation_assistant-windows-x64.zip` 更新为修复版，共 173 个条目、47,518,203 字节。SHA-256：`4d298f18ff6c1d73c862cd529c45629090f87cf4c6d28661b57fe582c4c4c3f3`。

**升级说明与限制：** 退出旧程序后完整解压新版，账号、服务和历史路径不变。旧版从未保存的检测目录不能恢复，需要首次检测并保存；之后直接复用。没有用用户 Token 访问真实供应商，联网质量仍由实际服务决定。本轮本地提交说明为 `fix: activate selected models and persist discovery catalog`。

**执行记录：** [模型启用、缓存与图标修复计划](superpowers/plans/2026-11-23-model-selection-cache-and-icon.md)。

## 2026-11-24：记住账号与 Windows 自动登录（第九轮）

**用户需求：** 每次启动都要重新输入账号密码，希望改善登录体验。

**实际改动：**

- 登录和注册页新增“记住账号”（默认开）与“下次自动登录”（默认关），两个选项联动。新开登录页仅恢复账号和选项，密码框保持空白。
- 成功认证/注册后才保存启动偏好；开启自动登录时由 Windows 当前用户 DPAPI 保护账号和密码材料，以密文保存，不使用机器范围保护或明文后备方案。
- 启动时仅尝试一次恢复，并再次通过原账号库验证；普通关闭保留选择，主动退出清除自动登录并返回手动登录页，切换账号更新最近登录信息。
- 格式损坏、解密失败或账号验证失效会清除无效自动登录并提示手动输入；保存偏好失败仍允许本次登录。清除凭据失败时不假装退出，也不会继续创建另一账号会话。
- 登录偏好使用严格版本/类型/大小检查、账号绑定、原子文件替换，写入失败保留旧文件。非 Windows 仅记住账号，自动登录选项禁用；账号、模型与历史目录不变。
- 启动检查工具支持登录页与自动恢复后的主窗口，输出隐藏主窗口中的真实账号名；示例截图为 `work/screenshots/login-remember-account.png`。

**验证：** Linux 最终回归 **452 passed，2 skipped**（Windows 原生检查），Windows 最终回归 **453 passed，1 skipped**（非 Windows 分支），退出码均为 0。共 454 项，较上轮新增 29 项。Windows 真实 DPAPI 往返与临时账号“登录保存 → 新实例自动进入 → 主动退出 → 新实例要求密码”集成通过。独立审查后补齐清除失败不切换账号的回归，复审规格与质量通过；`git diff --check` 通过。

**交付：** 新 Windows 包已构建并从下载副本解压启动，应用窗口图标有效、正常退出码 0，无需安装 Python。新文件 `C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261124-login.zip`，旧包保留；项目 `dist/translation_assistant-windows-x64.zip` 同步更新。ZIP 共 175 项，47,627,225 字节，CRC/散列检查通过且不含账号、登录偏好或历史文件。

SHA-256：`70b21220cf0b3870b3cb71d054da5fa7c32a06e2f2a6ec7993019a912031f4ea`。

**使用与限制：** 升级后登录一次并勾选“下次自动登录”，以后直接关闭再打开即可恢复。主动退出会关闭该选项。自动登录依赖当前 Windows 用户的保护能力，不提供跨设备登录同步；真实模型质量验证范围不变，未使用用户密码或 Token 进行测试。

**记录与提交：** [执行计划](superpowers/plans/2026-11-24-remember-login.md)、[验收记录](acceptance.md)；本轮本地提交说明 `feat: remember accounts and restore protected Windows logins`。

## 2026-11-29：首次同步 GitHub main（第十轮）

**用户需求：** 将现有代码推送到 `https://github.com/jmwang-up/tran_assitant.git` 的 `main` 分支。

**实际操作：**

- 确认本地 `main` 工作区干净，目标仓库为空，当前账号有推送权限。
- 新增 `origin` 指向用户指定仓库，通过普通推送上传现有提交，并建立 `main` 对 `origin/main` 的跟踪关系；保留全部已有提交历史。
- 本轮没有修改业务代码；源码、测试、设计/执行文档与构建脚本随已有提交上传。本条交付记录另作本地提交，同步到同一分支。

**验证：**

- `gh repo view jmwang-up/tran_assitant --json nameWithOwner,url,isEmpty,defaultBranchRef,viewerPermission` 确认首次推送前仓库为空，权限为 `ADMIN`。
- 只读复核覆盖 `main` 可达的 36 个提交、115 个历史路径和 232 个唯一 blob，未发现明显的账号/历史数据库、登录凭据文件、虚拟环境或构建产物；有限的 Token 与私钥签名检测无命中，未输出凭据内容。
- `git diff --check` 通过，退出码 0。
- `git push -u origin main` 成功，退出码 0，远端新建 `main` 分支。
- `git ls-remote origin refs/heads/main` 返回 `ffaabc58efa03c9c66bb996f8286ae1ad3abd3ca`，与首次推送的本地功能提交一致。记录归档后再以普通推送同步，并复核最终分支一致性。

**范围与限制：** 本轮为源码交付，没有重跑业务测试或重新打包 Windows；忽略的本地账号、翻译记录、虚拟环境及 `dist/` 未纳入推送。凭据检查为有限模式检查，不构成完整秘密审计。

**仓库：** [GitHub main](https://github.com/jmwang-up/tran_assitant/tree/main)。本轮记录提交说明为 `docs: record initial GitHub main delivery`。

## 2026-11-29：首尾空白兼容与自动中英互译（第十一轮）

**用户需求：** 文本末尾加回车或空格不应误报“句子不能跨越段落”；自动检测语言，支持中文译英文和英文译中文。

**根因：** 模型句子带尾部回车时，在清理边界空白前就触发空白行校验；请求正文此前也只统一行尾，没有清理首尾空白。翻译提示、讲解引用以及结果/历史标签固定按英文原文和中文译文处理。

**实际改动：**

- 共用原文归一化函数，清理输入与模型原句首尾空白，保留内部换行和段落；译文边界同步清理，空白字段拒绝。原有正文完整性、句序、跨段和位置检查继续有效。
- 新增本地中英方向识别，普通/流式请求均明确源语种、目标语种与规范化正文；保留流式逐步显示、失败不重发和迟到结果隔离。
- 中文输入时讲解英文译文，英文输入时讲解英文原文；解析、词汇、追问、语法标题与选句统一英文侧并继续校验引用。
- 主窗口支持中英文输入和动态目标语标签；历史详情/复制和总结材料标明各条方向，旧记录结构无需迁移。示例模式也可演示中译英。
- 流式预览的模型原句也做边界清理，保持段落显示一致；审查后缓存任务语言方向，计时/预览更新不再反复扫描长文。
- 更新 README、设计/规格入口、执行计划与验收记录；新增窗口→协调器→历史→追问→方向切换集成回归，全部使用示例数据。

**验证：** 最终 Linux 全量 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-bidirectional-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，**525 passed，2 skipped**（Windows 专属），共 527 项，较上轮新增 73 项。首尾空白、双向业务、UI、历史/总结及缓存修复均先观察失败再实现；独立审查修复一项长文本计时性能问题后复审通过，无遗留阻断，另有 3 项独立复核全部通过。

**Windows 验证：** Windows 11 / Python 3.12.10 x64 / PySide6 6.12.0，在临时隔离 venv 运行 `python.exe -I -B -u .build/validate_windows.py <项目路径>`，全量 **526 passed，1 skipped**（非 Windows 平台分支），退出码 0；使用随机测试注册表及进程内字体，未读取真实凭据。原生 PyInstaller 6.22.3 按现有 spec 构建，并以 `create_portable_zip.py` 归档通过；源码/测试/打包文件的构建前后快照一致。新下载 ZIP 解压后执行 `python.exe -I -B -u -X utf8 packaging/smoke_windows.py <解压目录>/translation_assistant.exe --require-icon`，显示本机账号窗口、应用图标存在，正常关闭退出码 0。

**Windows 交付：** `C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261129-bidirectional.zip` 及同名 `.zip.sha256`，旧下载包保留；项目 `dist/translation_assistant-windows-x64.zip` 同步更新。ZIP 为 175 项、47,633,130 字节，CRC、项目/下载副本 SHA-256 及各自校验文件通过，不含账号、登录偏好、模型设置或历史数据。完整解压新版运行，既有本机数据继续沿用。

SHA-256：`bc0e0c7eb332f0b458299b76a8c3365f020311c6fffa21b10f5cb865418c7104`。

**已知限制：** 中英混合按汉字数/英文单词数判断，数量相同且有汉字时选中译英，无线索时选英译中；比例接近、短引用或多术语文本可能误判，旧混合记录同样按此推断。没有使用真实供应商凭据验收翻译和讲解质量。

**执行记录：** [中英互译计划](superpowers/plans/2026-11-29-bidirectional-translation.md)、[验收记录](acceptance.md)。本轮本地提交说明为 `feat: add automatic bilingual translation and trim input edges`。

**远端同步（2026-11-29）：** 用户随后要求将本轮代码推送到远端 `main`。`git fetch origin main` 与 `git merge-base --is-ancestor origin/main main` 确认远端没有新增提交，本地仅领先功能提交 `5cefa05`，可正常快进。`git push origin main` 成功，退出码 0；`git ls-remote origin refs/heads/main` 核实远端为 `5cefa05f37f406f5c2cbda8db182203615025398`。本条推送记录另作本地提交并同步同一分支。

推送前只读复核本轮 26 个文本文件的增量，未发现明显用户数据、虚拟环境、构建产物或高置信凭据签名；`git diff --check` 通过。本次仅交付既有功能提交并补充记录，没有改动业务代码或重跑业务测试；Windows ZIP 保留在本地交付目录。记录提交说明为 `docs: record bilingual translation main sync`。

## 2026-11-30：粘贴完成自动翻译的命令层兜底（第十二轮）

**用户反馈：** 粘贴后正文出现，但没有自动开始翻译；用户表示多种粘贴方式都遇到该现象。

**排查边界：** 现有源码仍保留 `pasted → _on_submit`，11/29 交付 ZIP 中的相关字节码与源码一致。原逻辑的常规路径在 Linux、Windows offscreen 和私有 window station 的 qwindows 验证中均正常；没有直接复现用户环境的原始漏触发，不能将其归因为已证实的 Qt 或打包故障。原有测试仅直接调用 MIME 插入方法，遗漏了真实粘贴入口及漏通知场景。

**实际改动：**

- `Ctrl+V`、`Shift+Insert`、右键菜单、上方粘贴按钮及直接 `paste()` 统一进入显式粘贴命令。以文档修订判断是否写入内容，完成后明确发出一次通知，不再只依赖 MIME 插入回调。
- 命令执行期间抑制重复 MIME 通知，保留直接 MIME 插入的原有触发；普通手打、程序赋值和撤销不自动提交。粘贴后整段输入为空或没有插入任何内容时，不发出翻译请求。
- 右键菜单保留标准编辑动作，粘贴动作改接统一命令；使用自动关闭销毁的非阻塞菜单，修复审查发现的输入框销毁后访问已删除菜单异常。
- 新增真实剪贴板、真实菜单事件、连续粘贴、同文替换、无效内容及双语翻译/历史只保存一次等回归；更新使用说明和验收记录。

**失败与修复证据：** 将 MIME 回调暂替换为 Qt 原生插入（故障注入，模拟正文已出现但缺少通知），旧代码 **10 failed、10 passed**；完成统一命令后这些案例通过。菜单打开时删除输入框的新增回归也先观察到 `RuntimeError`，改用 `WA_DeleteOnClose + popup()` 后通过。当前粘贴专项为 30 项。

**最终验证：** Linux 命令 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-paste-final-verified .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，**555 passed、2 skipped**（Windows 专属），退出码 0。Windows 11 / Python 3.12.10 / PySide6 6.12.0 隔离快照全量为 **556 passed、1 skipped**（非 Windows 分支），退出码 0；共 557 项，新增 30 项。Windows 私有 station 的 qwindows 专项 **30 passed**，另有双语全链路 8 例通过。独立审查及菜单生命周期复审均通过，无遗留重要问题；`git diff --check` 通过。

**Windows 交付：** 使用隔离 Python 3.12.10 / PyInstaller 6.22.3 按现有 `packaging/windows.spec` 构建，`create_portable_zip.py` 归档。新包为 `C:\Users\jiami\Downloads\translation_assistant-windows-x64-20261130-paste-fix.zip` 及匹配文件名的 `.zip.sha256`，旧下载包保留；项目 `dist/` 同名日期包和通用 `translation_assistant-windows-x64.zip` 均已核对为本轮版本。ZIP **175 项、47,632,183 字节**，CRC、各副本/校验文件、运行时及无用户数据路径检查通过，EXE 的七张图标与 Qt ICO 均匹配源码。

SHA-256：`7a24b867310168aec524caa9ce5a878dcfbeb8d1f002e40557d31e1f6f9faf2e`。

从实际下载 ZIP 在全新目录解压，通过隔离 `USERPROFILE` 的临时包装器执行原始 `packaging/smoke_windows.py <解压目录>/translation_assistant.exe --require-icon --expect login`（Python 使用 `-I -B -u -X utf8`），实际显示本机账号窗口、图标存在，应用正常退出码 0；没有注册或发出翻译请求。源/测试/打包文件在验证、构建前后快照一致，冻结入口及五个相关模块也与验证源码逐一匹配。首次验证的临时目录回收曾遇 `WinError32`，临时验证包装器仅容忍目录回收异常，未放宽启动/图标/退出检查；第二次新目录验证启动与清理均成功，未修改产品或正式打包脚本。所有本轮临时环境和示例数据均已清理，辅助进程自行退出，没有终止其他进程。

**已知限制：** 尚未直接复现用户环境的原始漏触发原因，需以新包现场试用继续确认。第三方剪贴板工具把内容模拟为普通逐字键盘输入的特殊方式未实测；普通手打保持手动翻译。测试使用生成例文和临时账号/记录；Windows qwindows 粘贴测试在私有 window station 运行，没有操作用户 WinSta0 剪贴板或读取真实凭据。

本轮提交说明为 `fix: submit translations after explicit paste commands`。

## 第十三轮 · 桌面精读与学习 0.2.0

**需求与时间**　2026-11-30。完成产品讨论中的七项补充功能，以及模型试译与版本诊断、主界面历史与学习两项基础能力。执行顺序和验收范围见[执行计划](superpowers/plans/2026-11-30-reading-learning-workspace.md)。

**实际改动**

- 按账号记住自动、英译中或中译英。提交时确定整段方向及术语与领域，后续分析、追问和重试沿用。新历史保存实际方向，旧记录仍可通过原有规则读取。设置支持维护双向术语对，只有当前原文命中的词条会发给翻译服务。
- 原文、译文和语法片段可联动定位。长句支持查看主干、逐步还原修饰语、说明修饰对象。可选音标与断句重音提示配合本地英语语音，支持单词和整句的常速与慢速朗读。
- 主窗口增加“历史与学习”，包括按日期全文搜索、按句收藏、已存总结、带原句及译句的生词本和每日主动回忆。每日最多五项，熟悉后逐步延长间隔；重新登录保留进度。用户决定何时删除记录或卡片。
- Windows 选文速译使用用户主动启用的全局快捷键，获取受支持应用的当前选区，小窗独立显示流式译文并保存成功结果。主阅读任务和未提交的文本可继续使用。首选组合被占用时尝试备用键，主窗显示实际组合。
- 模型服务支持对当前草稿中的候选模型试译固定样句，返回中文和耗时。设置中显示 0.2.0 版本、平台、会话模型代号和错误阶段；诊断导出按白名单生成，不包含正文、密钥或服务地址。

**关键回归**　用实际窗口测试粘贴、双向高亮、保存英文译句中的词汇、从主界面复习，以及小窗被关闭后的错误记录。Windows 原生测试中发现首选热键被占用，同时 Qt 会通过 `windows_generic_MSG` 递送线程热键；加入备用键并同时处理两种 Windows 消息入口后，真实 Qt 事件循环每条消息只触发一次。通过一次带合成 WPF 文本框的端到端检查，当前机器自动选用 `Ctrl+Alt+F9`，只读取示例窗口中选定的 “rainy”。验证使用投递的热键消息，没有模拟用户键盘输入或读取剪贴板。

**验证命令与结果**

- Linux 使用 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-02-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，602 项通过，2 项 Windows 专属用例跳过。试译集成测试使用临时回环 HTTP 服务，核对固定样句、候选模型、单次请求、中文回复，以及历史未写入。
- Windows 11 x64、Python 3.12.10、PySide6 6.12.0，在隔离账号配置与同一源代码快照上执行 `python -I -B -u -X utf8 .build/validate_windows.py <快照目录>`，602 项通过，2 项非 Windows 分支跳过。新旧测试共 604 项。
- 原生 Windows 热键注册、Qt 消息与 UI Automation 示例选区校验通过。静音运行 `python -I -B -u .build/check_learning_voice.py`，本机 SAPI 英语语音完成慢速示例，从 Speaking 返回 Ready。
- Windows 环境执行 `python -m PyInstaller --noconfirm --clean --workpath <临时工作目录> --distpath <临时输出目录> packaging/windows.spec`，再用 `packaging/create_portable_zip.py` 的归档函数校验并打包。所用源码、测试与打包文件在交付时再次比对一致。
- 完整解压后，使用 `packaging/smoke_windows.py <解压后的 EXE> --require-icon --expect login` 检查登录窗口；在另一套临时用户数据中生成示例账号并检查 `--expect main`。两个窗口均显示正确、图标存在且正常退出。交付包 CRC、三个副本 SHA-256、SAPI 组件及归档路径检查通过，未打入账号、历史或配置。

**交付**　Windows 下载目录中的 `translation_assistant-windows-x64-0.2.0.zip`，以及项目 `dist/` 下的版本包、通用包与对应校验文件。ZIP 共 219 项，58,126,953 字节，SHA-256 为 `d1d1b49482c5ef2237314dd72ad068e898fa6b5961fe13cf437bcdc7a2920139`。

**已知限制**　跨应用选文取决于控件是否公开可访问的文本选区，图片和扫描 PDF 需先提取文字；单次选区上限为 32,000 个 UTF-16 单元。本机朗读需已安装英语语音，语音测试验证了引擎执行，未评估扬声器效果。音标、断句、语法修饰关系与首选译法的实际质量依赖模型，验证未使用用户密钥或商业服务。手动选择方向前保存的旧记录缺少方向字段，读取时仍采用原检测规则。

**2026-12-01 交付复核**　重新核对 98 个测试、打包及产品源文件与 Windows 构建快照一致，下载包和项目中的两个副本均通过 CRC 与 SHA-256 检查。已清理这次创建的临时 Windows 构建目录和示例账号。

## 第十四轮 · 英语考试备考 0.3.0

**需求与时间**　2026-12-01。用户希望翻译助手帮助备考，并确认大学英语四、六级、考研英语、雅思和托福都需要。结合原有翻译和逐句追问，新增离线短练习及针对所选句子的 AI 备考讲解。[执行计划](superpowers/plans/2026-12-01-exam-practice.md)

**实际交付**

- 主窗口可直接进入“考试备考”，“历史与学习”中也有同名页签。首次使用默认为四级，可选择四级、六级、考研英语（一）和（二）、雅思学术类和培训类、托福 iBT 七个方向。返回翻译可继续编辑原稿。
- 各方向 5 道原创小练习，共 21 道客观选择和 14 道书面练习。注册本机账号后无需配置模型即可作答。选择题提交后显示答案、解析，书面题先作答，再对照参考及要点自行标记。已做进度、目标和错题状态保存在当前账号的数据库。书面作答草稿仅在当前会话的界面内保留。
- 重练可聚焦需巩固的题目，也可在完成后再练整组。切换目标或模式能恢复尚未提交的当前草稿。补充了错题列表的更新逻辑，用户中途切回普通练习时新答错的题也能加入尚未完成的错题轮次。
- 选中阅读窗口中的英文句子后，“AI 备考讲解”按本机账号所选考试请求已有模型，用句中的表达讲解一个考点并留下练习。它使用现有逐句追问上下文，保留手工输入的提问草稿。账号隔离、停止接收旧任务及模型服务规则沿用原实现。

**材料来源与边界**　题干、解析及参考答案为本轮原创。练习页另设固定官方资料入口，点击才会打开浏览器。四、六级链接到[教育考试院笔试说明](https://cet.neea.edu.cn/html1/folder/16113/1586-1.htm)，考研链接到[研招网的英语一和英语二区别说明](https://yz.chsi.com.cn/kyzx/bkzn/202506/20250618/2293390155.html)，雅思分别链接到[学术类样题](https://ielts.org/take-a-test/preparation-resources/sample-test-questions/academic-test)与[培训类样题](https://ielts.org/take-a-test/preparation-resources/sample-test-questions/general-training-test)，托福链接到[ETS 备考资料](https://www.ets.org/toefl/test-takers/ibt/prepare.html)。

**已知限制**　这些短练习集中在阅读、词句、翻译与书面表达，未覆盖完整模拟卷或听说测评。书面题的掌握状态来自用户自评，不能换算官方分数。AI 备考讲解需要启用语法讲解并配置模型，会按其服务规则计费。集成测试使用示例客户端，实际讲解质量取决于所选模型。

**验证命令与结果**

- Linux 运行 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran-030-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，614 项通过，2 项 Windows 专属用例跳过。Windows 11 x64 使用 Python 3.12.10 对同一快照执行 `python -I -B -u -X utf8 .build/validate_windows.py <快照目录>`，614 项通过，2 项非 Windows 分支跳过。两端各收集 616 项。
- 在 Qt 界面中分别完成七个方向的全部 35 道题，核对选择题反馈、书面题自评和重新打开后的进度。错题轮次中途切换模式并新增错题的回归用例，修复前失败、修复后通过。
- 使用 PyInstaller 6.22.3 执行 `python -m PyInstaller --noconfirm --clean --workpath <临时工作目录> --distpath <临时输出目录> packaging/windows.spec`，通过 `packaging/create_portable_zip.py` 归档。交付时再次核对 103 个源码、测试、打包和项目元数据文件与构建快照一致。
- 对实际解压出的程序执行 `packaging/smoke_windows.py <EXE> --require-icon --expect login` 和 `--expect main`，分别显示登录窗口和临时示例账号的主窗口，图标正常，退出码均为 0。随后通过 Windows 辅助功能接口点击“考试备考”，选择并提交四级阅读题，确认显示“下一题”，关闭程序后复核示例数据库只记录了这一题的正确结果。

**Windows 交付**　下载目录中的 `translation_assistant-windows-x64-0.3.0.zip` 和项目 `dist/` 下的版本包、通用包均通过 ZIP CRC 和 SHA-256 复核。包内 219 项，共 58,153,554 字节，三个副本及各自的校验文件均匹配 `b9cd8735b7af60ebaf2e86b59b9d575c7006c62a7eceb409920975085c0b4be1`。

临时构建文件、示例账号及答题数据库已清理。临时 Windows 配置目录内有两个输入法日志仍被输入法进程占用，清理时予以保留。两份日志均在仓库与交付包之外。

## 第十五轮 · 大模型动态出题 0.4.0

**需求与时间**　2026-12-02。用户希望各考试方向可以持续换题，结合已配置的大模型动态出题，并确认续做、重做原题和同考点新题的方案。[执行计划](superpowers/plans/2026-12-02-generated-exam-practice.md)

**本轮改动**

- 在考试备考中默认打开「AI 出题」。按七个考试方向分别提供阅读、翻译或写作类题型。每组生成 3 题，针对一道错题再练时生成 1 题。普通生成和同考点生成均由用户点击触发，沿用该账号已选模型。原 35 道原创题保留在「离线示例」，已有进度仍可读取。
- 请求携带部分近期题干及相应考试、题型信息，同考点练习额外提供原题题干和考点。生成后校验条数、字段、答题形式、选项和答案对应关系。同一考试下，已保存或本组内的重复题干在统一大小写、空白及兼容字符后会被拒绝。整组成功才写入，失败可重试。
- 本机数据库保存题目快照、分组、作答草稿和掌握状态。切换已保存题组可继续以前的练习，重做错题与同考点新题分别记录结果。选择题按已存答案判定，书面练习对照参考答案自行评定。
- 模型请求在后台执行，等待期间有进度指示并可取消，也可返回翻译继续工作。更换模型、切换出题目标、退出账号和关闭窗口会使相关在途结果失效。

**已知限制**　模型生成原创备考练习的准确度和难度取决于服务。重复检查可以识别规范化后相同的题干，近义改写仍可能出现。书面题采用自评。取消会丢弃本次结果，已经发出的请求仍可能由服务方计费。协议与交互测试使用本机示例模型服务。

**专项验证**

- 使用真实 Qt 控件和临时 SQLite 数据库，通过确定性的示例模型逐个选择七个考试方向下的 34 种考试与题型组合，每组生成 3 道，实际提交并核对了 102 道题的记录，客观题和书面自评两条路径均通过。
- 本机回环 HTTP 服务的集成测试经真实登录会话、主窗口、已保存的模型配置和 Chat Completions 适配器发出三次显式请求，依次得到 3、3、1 道练习。核对近期题干、错题考点、原题保留及重新登录后的续做。另用延迟回复验证生成中切换账号后不会保存迟到结果。
- 新增回归覆盖在最后一道错题上再次答错、退出后恢复错题或已完成题组重练的草稿、保存失败时控件仍指向原题组。模拟并发生成相同题干时，只有一组能完整写入。

**全量验证**　Linux 执行 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran04-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，共收集 649 项，647 项通过，2 项 Windows 专属用例跳过，耗时 49.47 秒。

Windows 11 x64 在独立账号设置与冻结源码上执行 `python -I -B -u -X utf8 .build/validate_windows.py <快照目录>`，647 项通过，2 项非 Windows 分支跳过，耗时 65.74 秒。以 Python 3.12.10、PySide6 6.12.0、PyInstaller 6.22.3 运行 `python -m PyInstaller --noconfirm --clean --workpath <临时工作目录> --distpath <临时输出目录> packaging/windows.spec`，并用 `packaging/create_portable_zip.py` 的归档函数打包。测试、产品、版本元数据和打包源码共核对 111 个文件。

**Windows 实机验证**　从新 ZIP 解压，分别用 `packaging/smoke_windows.py <EXE> --require-icon --expect login` 和 `--expect main` 验证登录窗口与示例账号主窗口，均显示图标并正常退出。另以独立临时账号和本机 HTTP 服务连续两次启动 EXE，通过 Windows UI Automation 点击「考试备考」、生成和提交四级题。重新启动后直接显示第 2 题，没有额外请求；再点击「再来一组」，收到包含近期题干的第 2 次请求。示例数据库内共有 2 组、6 个不同题干和 1 条正确作答。

**交付**　Windows 下载目录 `C:\Users\jiami\Downloads\translation_assistant-windows-x64-0.4.0.zip` 和项目 `dist/` 中的版本包、通用包均已交付，保留原 0.3.0 版本包。三个副本及各自的校验文件均通过复核，ZIP 通过完整 CRC 校验，共 219 项，58,178,715 字节，SHA-256 为 `f05cde56df405f05882a1c064040827073ffb2bf9de6c1ee90c0189cf03a7217`。

已清理临时构建环境、示例账号和测试数据库。系统输入法占用的两份日志留在临时配置目录中，位于仓库和发布包以外。

## 第十六轮 · 按考试背单词 0.5.0

**需求与时间**　2026-12-02。用户希望根据考试类型背单词，词表按当前考试范围确定，使用静态内容。[执行计划](superpowers/plans/2026-12-02-exam-vocabulary.md) · [来源、核对方法和各方向收词量](exam-vocabulary.md)

**实际交付**

- 主窗口和「历史与学习」均可进入「背单词」。七个方向共 10,821 个不同词形键，四级 4,133 词、六级 5,418 词、考研英语一 4,805 词、英语二 4,804 词、雅思学术类和培训类各 5,055 词、托福 6,991 词。考试范围、中文释义和精选双语例句随程序发布。
- 四六级按教育考试院现行公开大纲提取基础和星号词，处理同形词、拼写变体与专名，并优先呈现精选词及相关派生词。考研结合 2027 年版大纲书目与研招网的说明，雅思及托福结合当前官方任务范围；这些方向的扩展词采用固定版本 ECDICT 的考种标签。收录数据附 MIT 授权。
- 先回忆英文，再查看释义，标记「记住了」或「还不熟」。精选的 196 个词提供原创英文例句和中文翻译，146 条人工校订补充常用义、词性、大小写或专名。可手动调用本地英语语音朗读。
- 每天每考试默认 10 个新词，到期旧词优先；完成后可主动追加 10 个。「还不熟」次日重见，连续记住按 1、3、7、14、30 天复习。账号、考试及出题模块的目标分别保存，保留阅读输入。并发及重复评分在同一事务内复核当前词，避免重复扣减名额。

**专项验证**　运行 `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_exam_vocab_workflow.py tests/test_exam_vocabulary_page.py tests/test_exam_vocabulary_store.py tests/test_exam_vocabulary_catalog.py tests/test_exam_word_cards.py`，11 项通过。覆盖七个词表与全部释义、精选例句、账号切换、旧库升级、重启恢复、每日追加、复习日期、并发评分和无模型调用。额外核对归档词典、授权与源数据构建流程。词库 TSV 为 937,870 字节，SHA-256 为 `9db67beb29230f564ccfdad9f938812b1eda0aa5913d7771ad5c123dc876feaf`。

**已知限制**　考研英语没有按 2027 纸质大纲附录逐词核验；雅思、托福扩展词为面向考试能力的编选范围。扩展词以释义为主，双语例句集中在精选卡。朗读依赖系统提供英语语音。

**验证与构建**　Linux 运行 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran05-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，660 项中 658 项通过，2 项 Windows 专属用例跳过，耗时 55.17 秒。用固定源文件重新运行 `tools/build_exam_vocabulary.py`，生成的词库与发布文件逐字节一致。在主窗口 720 × 480 尺寸下，逐一切换七个方向并显示精选词释义和例句，背词面板无需横向滚动。

Windows 11 x64 使用 `python -I -B -u -X utf8 .build/validate_windows.py <快照目录>` 运行全量回归，658 项通过，2 项非 Windows 分支跳过，耗时 69.84 秒。使用 Python 3.12.10、PySide6 6.12.0、PyInstaller 6.22.3 按 `packaging/windows.spec` 构建，再通过 `packaging/create_portable_zip.py` 归档。构建快照共 125 个文件，解压所得 TSV 和 ECDICT 授权与仓库版本逐字节一致。

**Windows 实机与交付**　在隔离配置中从 ZIP 解压运行，登录与示例账号主窗口均能正常显示图标并退出。未配置模型的示例账号点击「背单词」，展示 lecture、查看释义并标记「记住了」。第二次启动后显示 schedule，核对释义和数据库中已学词数为 1。下载目录中的 `translation_assistant-windows-x64-0.5.0.zip` 与项目 `dist/` 下的版本包、通用包共有三个副本。三者 CRC、SHA-256 及对应校验文件全部匹配。ZIP 含 221 项，58,579,972 字节，SHA-256 为 `e7b75122008f3120989766ce6002170486d7b773732d4566f51a087211cdc34a`。

## 第十七轮 · 背单词回看 0.5.1

**需求与时间**　2026-12-02。用户在背词时需要找回前面学过的单词，继续保留当前学习位置。

**本轮改动**

- 背词页提供「上一个词」「下一个词」和「返回当前进度」。回看时可在下拉列表中直接选择当前考试的已学词，查看释义、已有例句和译文，或朗读屏幕上的词。当天学习结束后也能进入回看。
- 每个账号、每个考试方向单独浏览。按最近一次有效评分倒序排列，每个词只显示一次。已学词的显示和朗读均不写入评分、学习名额或复习日程。
- 返回学习时保留当前卡原先的释义展开状态；如果学习进度已在其他窗口推进，则回到最新任务并隐藏新卡的释义。
- 旧版数据库升级时保留原有学习记录。0.5.0 缺少最后一次复习顺序，未在新版评分的旧词按首次学习日期和同日录入顺序倒序呈现。新版评分在原学习事务内记录顺序，重复点击不会改变排序。

**专项验证**　使用真实 Qt 学习窗口和临时 SQLite 数据库验证前后翻词、下拉列表跳转、外部进度刷新、切换考试及账号、重开后回看和当天学完后返回。回看前后的数据库转储完全一致。真实 720 × 480 主窗口中从已学的第四个词跳回 lecture，再返回当前词 deadline；导航按钮可见且词卡没有横向滚动。

**验证命令与结果**　`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_exam_vocab_browse.py` 共 5 项通过，包括当前恰好是最近一次评分的到期词时优先回看另一个词。两项新增存储回归验证了 0.5.0 表结构直接升级及并发评分下的回看顺序。Linux 完整执行 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran051-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，665 项通过，2 项 Windows 专属用例跳过，耗时 54.97 秒。

Windows 11 x64 对相同的 126 文件快照执行 `python -I -B -u -X utf8 .build/validate_windows.py <快照目录>`，665 项通过，2 项非 Windows 分支跳过，耗时 72.80 秒。使用 Python 3.12.10、PySide6 6.12.0 和 PyInstaller 6.22.3 按 `packaging/windows.spec` 构建，再通过 `packaging/create_portable_zip.py` 归档。

**Windows 实机验收**　在隔离示例账号中从 ZIP 解压后启动程序三次。先学习 lecture、schedule，当前词变为 assignment。再次启动后展开 assignment 的释义，实际点击「上一个词」依次看到 schedule、lecture，又通过「下一个词」回到 schedule；返回当前进度时 assignment 的释义仍然展开。第三次启动后再核对最近学过的词和当前进度。三个阶段的已学词数均为 2，今日剩余新词数均为 8，回看和重启前后的词汇进度表逐项相同。

**交付**　`C:\Users\jiami\Downloads\translation_assistant-windows-x64-0.5.1.zip`、项目 `dist/` 中的版本包和通用包，三个副本与校验文件均通过 SHA-256 及 ZIP CRC 复核。ZIP 共 221 项、58,582,579 字节，SHA-256 为 `4d3cf1f5fc0faaf1c6dc430139236f5adfd013f4d7ae409d614951642d30240a`。

## 第十八轮 · 背词英美音标与后台智能总结 0.5.2

**需求与时间**　2026-12-03。背词时需要同时看英式、美式音标。生成智能总结时需要能收起报告窗口，继续翻译和学习。[执行计划](superpowers/plans/2026-12-03-phonetics-background-summary.md) · [验收场景](acceptance.md#二十二052-背词音标与后台总结)

**使用变化**

- 七个考试方向共 10,821 个不同词形，单词下方显示英式和美式音标，离线可用。看释义、到期复习和回看使用屏幕上当前词的音标。较小窗口展开释义时，会滚动到能同时看清音标和释义的位置。
- 智能总结保留生成前的范围、条目数及模型确认。生成窗口可最小化，点「后台运行」、右上角关闭或按 Esc 也可收起。点「历史与学习」中的「查看总结进度」恢复同一任务。期间可正常翻译，新增的记录保留给下次总结。
- 成功时自动保存到当前账号的「总结报告」，通过主窗口状态栏提示。后台失败可查看原因，写盘失败时可先复制已生成的报告。点「停止生成」或退出账号、程序会取消等待并丢弃迟到的回复。

**已知限制**　部分音标以地区发音规则自动转写，可能误判低频词。一个词形可列出多个读法，尚未逐义标注。「朗读」使用系统已安装的英语语音。后台总结需要程序保持运行、账号保持登录；服务端可能继续处理已经发出的请求。[音标来源、授权与重建方法](exam-vocabulary.md#离线英美音标052)

**音标及交互回归**　运行 `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_exam_pronunciations.py tests/test_exam_vocab_workflow.py tests/test_exam_vocab_browse.py tests/test_history_ui.py tests/test_summary_dialog.py --tb=short`，33 项通过。逐词校验双口音、实际登录后边总结边翻译、恢复同一任务、保存失败仍可复制，以及换账号后旧回复失效。720 × 480 主窗口逐一检查七个方向，展开释义时可同时看清音标和释义。按词库说明运行 `tools/build_exam_pronunciations.py` 并用 `cmp` 比较，结果逐字节一致。音标 TSV 共 452,581 字节，SHA-256 为 `3b8ad6c09bc85cca518602b0bc5cd932175112c748e0449e8778dd6bd4d4d3cd`。

**Linux 完整回归**　运行 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran052-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，674 项通过，2 项 Windows 专属用例跳过，耗时 63.51 秒。

**Windows 完整回归与构建**　Windows 11 x64 对同一份 133 文件快照运行 `python -I -B -u -X utf8 .build/validate_windows.py <快照目录>`。第一次在设置试译的 Qt 事件循环中中止，随后单独重跑完整套件，674 项通过，2 项非 Windows 分支跳过，耗时 70.61 秒。使用 Python 3.12、PySide6 和 PyInstaller 按 `packaging/windows.spec` 构建，通过 `packaging/create_portable_zip.py` 归档。ZIP 内的音标表、释义词库及其授权文件均与仓库版本逐字节一致。

**Windows 解压实测**　从 ZIP 解压运行，核对登录窗口、主窗口图标与正常退出。用未配置模型的临时账号学习 lecture、schedule，展开释义、前后回看并重启，英美音标均跟随屏幕上的词，回看前后学习进度一致。另一临时账号使用本机模拟模型服务，让总结请求保持等待。在真实窗口最小化报告、恢复进度、点「后台运行」，然后回到主窗口完成一次流式翻译。核对新译文先于报告入库，整个过程仅发出一次总结请求、保存一份报告，后台完成时没有弹窗。此项验证使用模拟服务，未调用付费模型。

**交付**　Windows 下载目录 `C:\Users\jiami\Downloads\translation_assistant-windows-x64-0.5.2.zip` 及项目 `dist/` 的版本包、通用包均已生成。对三个副本执行 SHA-256、校验文件和 ZIP CRC 复核，结果一致。ZIP 共 224 项，58,734,180 字节，SHA-256 为 `d4ba837c60cfb78b4b4a65ff41f93bd6688e7b49f3e14c43a7768d247cbe3159`。

## 第十九轮 · 考试词卡英式与美式朗读 0.5.3

**需求与时间**　2026-12-03。词卡已有两套音标，原来的单个「朗读」按钮优先使用美式系统语音，无法分别试听，也看不出用的是哪种口音。[执行计划](superpowers/plans/2026-12-03-vocabulary-accent-playback.md) · [验收场景](acceptance.md#053-英式美式分别朗读)

**操作与改动**

- 单词下方分别显示「英式朗读」和「美式朗读」，各自紧邻对应音标。新词、到期复习和已学词回看均朗读当前显示的单词。单词和学习阶段共用标题行，小窗口在出现发音提示后仍可直接点击另一种口音。
- 英式请求匹配 `en_GB`，美式请求匹配 `en_US`。选中后再核对系统引擎实际返回的地区与语音。界面显示本次口音与语音名称；电脑缺少对应地区语音时，改用该地区的内置离线词音，并标明「内置发音」。
- 切换口音、翻词、离开背词页或退出账号会停止原有播放。两种口音均随词卡离线提供，试听沿用原有学习位置和评分。

**已知限制**　内置发音使用语音合成，音色可能比系统语音机械。每个词每种口音提供一种示范读法，部分同形词还有其他读音。实际出声需要可用的音频输出设备。句子朗读和译文页关键词朗读继续使用系统英语语音。

**词音校验**　两个随包音频库各含 10,821 个 MP3。用 libmpg123 独立解码全部 21,642 段，均得到非静音 PCM。按两种口音单独合成并重新编码 `I`、`lecture`、`schedule`、`water`、`résumé` 等样词，与发布音频逐字节比对一致。英式库 21,389,130 字节，SHA-256 为 `8dbc937431699742eca3641260e9ce918de1291a69ba6f6777d7f08d600717dd`；美式库 22,004,038 字节，SHA-256 为 `3606879040103373d4d88618b7067ed7189e9b0dd7977f1f304cef47d8e16d91`。校对时发现旧音标生成工具会截断批次最后一个词的词尾。修正输入终止符后重建音标表，仅修正了 `x-ray` 的英式和 `yoghurt` 的美式。[生成工具、来源及复现命令](exam-vocabulary.md)

**专项测试**　执行 `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_exam_vocab_workflow.py tests/test_exam_vocabulary_page.py tests/test_exam_vocab_browse.py tests/test_pronunciation_accents.py tests/test_reading_tools.py --tb=short`，27 项通过；另运行 `tests/test_exam_word_audio.py tests/test_exam_pronunciations.py`，7 项通过。在 720 × 480 主窗口逐一打开七个考试方向，验证显示口音提示后两个按钮仍可触及、展开释义时可对照音标，长读法可在卡片内折行。

**两平台回归**　Linux 运行 `QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME=/tmp/tran053-final .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short`，685 项通过，2 项 Windows 专属用例跳过，耗时 63.96 秒。Windows 11 x64 对与工作树一致的 140 文件快照运行 `python -I -B -u -X utf8 .build/validate_windows.py <快照目录>`，685 项通过，2 项非 Windows 分支跳过，耗时 76.85 秒。

**原生 Windows 播放**　测试机的 Qt SAPI 枚举到美式 Microsoft Zira Desktop，未检出英式系统语音。通过真实 Qt 后端朗读 `schedule`，美式匹配 `en_US` 的引擎与音色，语音状态从 Speaking 回到 Ready；英式使用内置发音，播放至 EndOfMedia。另直接播放 `lecture` 的两段内置音频，均达到 EndOfMedia。

**Windows 解压实测**　使用 PyInstaller 的 `packaging/windows.spec` 完成构建，通过 `packaging/create_portable_zip.py` 归档。把 ZIP 解压到新的临时目录，用示例账号在未配置模型的情况下打开背词页。在新词及已学词回看中实际点击英式、美式朗读，界面分别显示「英式朗读 · 内置发音」和「美式朗读 · 系统语音 Microsoft Zira Desktop」。Windows Core Audio 按程序进程监测输出，在两种口音下都测到声音信号。朗读和回看没有额外计入一次学习。

**交付**　`C:\Users\jiami\Downloads\translation_assistant-windows-x64-0.5.3.zip` 和项目 `dist/` 下的版本包、通用包共三个副本。使用 `.build/dial053_check_delivery.py` 逐一校验 ZIP CRC、SHA-256、随包资源和源文件快照。ZIP 共 227 项，88,492,977 字节，SHA-256 为 `bc74c7d07af785acb5ddc0d3199cc0e0f1212a7b9563c53b80a781302cb4eb28`。
