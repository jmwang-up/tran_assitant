# Windows 便携版打包执行计划

> **For agentic workers:** Use superpowers:subagent-driven-development or superpowers:executing-plans for implementation; steps track actual validation, not inferred success.

**Goal:** 交付可以解压直接运行的 Windows x64 程序，并保存可重复构建的配置与验证证据。

**Architecture:** 通过 WSL interop 使用现有 Windows Python 3.12 x64，在隔离环境安装打包依赖；PyInstaller onedir 收集 Python、Qt Widgets/平台插件、SSL 和 SQLite 运行时，完整目录压缩为 ZIP。账号与配置仍由应用在用户目录创建，不进入安装包。

**Tech Stack:** Windows Python 3.12、PySide6、PyInstaller 6、标准库 zipfile/hashlib、PowerShell。

## 约束

- 使用当前功能完整版本，不添加业务功能；保持本机账号、独立配置、历史记录和智能总结行为。
- 使用原生 Windows Python，产物必须是 PE x64 `.exe`，不能用 Linux 可执行文件替代。
- 不改动全局 Python 安装，不打包真实账号、模型凭据、历史数据或整个开发工作区。
- ZIP 必须包含完整 onedir 目录及依赖，提供简短使用说明与 SHA-256。
- 构建完成后实际启动打包后的登录窗口，确认退出正常；离线测试不代替真实模型服务验证。
- 更新迭代与验收文档，完成本地 Git 提交；二进制交付包位于被忽略的 `dist/`，不进入 Git。

## Task 1：更新并验证打包配置

**Files:** 修改 `packaging/windows.spec`、`.gitignore`；新增 `packaging/build_windows.ps1`、`packaging/requirements-windows.txt` 及有必要的纯标准库构建辅助脚本。

- [x] 删除过时的 `cipher`、`a.zipped_data`、`a.zipfiles`，用 `Path(SPECPATH).resolve().parent` 固定项目路径。
- [x] 使用 `PYZ(a.pure)`、`COLLECT(exe, a.binaries, a.datas)`，禁用 UPX，保持 windowed onedir。
- [x] 固定本轮实际使用的打包版本；编写可在 Windows 重新构建的入口和使用说明，失败返回非零，不报告不存在的产物。

## Task 2：原生 Windows 构建与运行验证

**Commands:** 使用现有 Windows Python 创建独立虚拟环境，安装项目依赖、测试依赖和 PyInstaller；用绝对路径执行测试与 spec。

- [x] 确认 Windows 版本、Python 3.12 x64 与 interop；只在隔离构建环境安装依赖。
- [x] 在 Windows 隔离 QSettings/用户数据运行离线回归，确认退出码及结果。
- [x] 构建完整目录；检查 `MZ`/PE x64 头、Qt `qwindows.dll`、SQLite 与 SSL 运行时。
- [x] 用打包程序实际启动本机登录窗口，观察窗口标题/进程，关闭后正常退出。

## Task 3：交付与归档

**Files:** ZIP/SHA256/使用说明位于 `dist/`；更新 `README.md`、`docs/iterations.md`、`docs/acceptance.md` 与本计划。

- [x] 压缩完整目录，核对归档没有账户数据或凭据；生成 SHA-256 与构建版本记录。
- [x] 记录真实验证结果和未验证内容，独立审查打包入口与产物完整性。
- [x] 本地 Git 提交，并向用户给出 ZIP 路径、解压后运行步骤和提交短哈希。

## 本轮验证结果

- 原生 Windows Python 3.12.10 x64 / PySide6 6.12.0 / PyInstaller 6.22.3 完成构建。
- Linux 与 Windows 全量离线回归各 394 passed；Windows 测试隔离注册表，offscreen 进程从已有系统字体加载 Segoe UI。
- 构建程序及 ZIP 新解压产物均显示本机登录窗口、关闭退出码 0；启动环境移除开发 Python/Qt 路径。
- 172 个 ZIP 条目 CRC 通过，47,524,006 字节，SHA-256 为 aa25d7bb06e5b021381c99072d02b3b7d46877c055944a45c86bb03b0bb52662。
- ZIP 和校验文件位于 dist/；Windows 下载目录有带日期副本，散列核对一致。
- 本计划与迭代、验收记录及构建脚本一同本地提交，不将二进制或用户数据提交到 Git。
