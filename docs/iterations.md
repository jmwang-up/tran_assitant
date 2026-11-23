# 迭代记录

每轮完成后补充本文件，并在本地 Git 提交。提交历史中的说明与本文件共同记录功能演变。

## 2026-11-23：阅读界面、流式翻译与多模型设置（第三至第五轮补记）

此前三轮已经完成但尚未提交，本次按最终相互依赖的实现统一归档，不虚构此前的独立提交。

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
