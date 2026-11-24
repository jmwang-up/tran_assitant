# 记住账号与自动登录执行计划

**Goal:** Windows 用户成功登录后可记住账号并选择下次自动登录，避免反复输入，主动退出后重新验证。

**Architecture:** 使用独立的 `login-state.json` 记录启动偏好与最近账号。自动登录凭据由 Windows 当前用户 DPAPI 加密保护，启动后解密并走现有 `AccountStore.authenticate`；不以账号 ID 或明文配置绕过密码验证。正常关闭保留，主动退出清除；损坏或失效时回到登录页。

## 产品行为与约束

- 登录页增加“记住账号”（默认勾选）和“下次自动登录”（默认不勾选）；自动登录意味着记住账号，取消记住账号同时取消自动登录。
- 成功登录/注册后才保存偏好。错误密码、确认密码不一致、取消窗口均不改写已保存状态。
- 自动登录只在应用启动尝试一次，失败显示可读提示并回登录页；主动退出清除自动登录，保留用户选择记住的账号，切换时不自动弹回旧会话。
- 自动登录数据只能由同一 Windows 用户解密；不保存明文密码、不把解密密码回填到界面。不支持保护的环境仅提供记住账号，不使用明文或自制密码学替代。
- DPAPI 使用当前用户作用域、`CRYPTPROTECT_UI_FORBIDDEN`、空 PromptStruct，正确释放返回内存；不使用 LocalMachine 作用域。
- 原有账号、模型、历史和报告不迁移、不覆盖。启动偏好属于当前 Windows 用户最近一次登录，不混入其他用户的模型配置。
- 记住状态写入采用临时文件替换。保存失败明确提示，本次正常登录仍可继续；主动退出若不能清除持久凭据，应提示并保持会话，不能假装已退出。
- 每轮记录并本地提交，重建 Windows 包；不提交真实登录状态、凭据或构建环境。

## Task 1：保护与持久化

**Files:** `src/translation_assistant/credential_protection.py`、`login_state.py`；`tests/test_login_state.py`、`test_credential_protection.py`。

接口：`WindowsDPAPIProtector.available: bool`，`protect(data: bytes) -> bytes`，`unprotect(data: bytes) -> bytes`，失败 `CredentialProtectionError`。

`LoginPreferences(username: str = "", remember_account: bool = True, auto_login: bool = False)`；`LoginStateStore(path: Path, *, protector=None)`；`can_auto_login: bool`；`load_preferences() -> LoginPreferences`；`save_login(user: LocalUser, password: str, *, remember_account: bool, auto_login: bool) -> None`；`restore(accounts: AccountStore) -> LocalUser | None`；`clear_auto_login() -> None`；异常 `LoginStateError`。

JSON 版本 1，字段为版本/账号/两个布尔偏好/受保护凭据的 Base64。加密材料包括账号与密码，解密账号必须匹配偏好中的账号，再调用正常验证；非法格式、不同账号、失效密码/不存在账号均不可恢复。非 Windows 默认不支持自动登录；测试可注入保护适配器，真实 DPAPI 往返仅在 Windows 测试。

- [x] 先红测：用户名恢复、加密凭据重开、无明文、关闭自动登录、非法格式/解密失败、账号不匹配、失效密码、写盘失败不丢旧文件。
- [x] 实现保护与文件存储，运行针对性测试，原账号库与密码派生规则不变。

## Task 2：登录界面

**Files:** 修改 `ui/login_dialog.py`，扩展 `tests/test_login_dialog.py`。

`LoginDialog(..., *, login_state: LoginStateStore | None = None)` 保持旧入口。公开控件 `remember_account_checkbox`、`auto_login_checkbox`；`show_notice(message: str)` 用于启动恢复失败提示。构造时只加载账号/偏好，不解密/显示密码；认证成功后调用 `save_login`，写入失败警告但仍允许本次登录。无保护支持时禁用自动登录并说明。

- [x] 红测两个选项联动、恢复账号、成功才保存、失败/取消不写、保存失败可继续及不支持平台。
- [x] 实现并验证原有登录注册交互不回归。

## Task 3：启动和退出装配

**Files:** 修改 `user_session.py`、`__main__.py` 与账号页提示；新增 `tests/test_login_resume.py`。

`DesktopController(..., login_state=None)`；`start()` 只恢复一次；`show_login(message=None)` 不自行恢复；`logout()` 清除自动登录后才关闭会话。main 构造 `LoginStateStore(root / "login-state.json")` 并调用 `start()`，正常关闭不清除偏好。

- [x] 红测重启进入正确账号/配置、关闭保留、退出不恢复、切换用户、失败回登录及清除失败不假退出。
- [x] 实现装配，原模型/历史/迟到响应隔离规则保持。

## Task 4：验收、更新包与归档

- [x] 独立审查保护边界、文件写入、Qt 生命周期和退出语义，处理重要问题。
- [x] Linux/Windows 全量回归；Windows 真实 DPAPI 测试使用临时假账号，不接触用户凭据。
- [x] 原生重建 Windows，ZIP 完整性/校验/图标/解压启动验证，交付新的日期文件并保留旧包。
- [x] 更新 README、迭代与验收、本计划，做本地 Git 提交，最终给出新版包和使用方法。

## 完成证据

- TDD 覆盖记住偏好、自动恢复、退出与切换；独立审查的切换失败问题已补回归并修复，复审通过。
- Linux 452 passed/2 Windows-only skipped；Windows 453 passed/1 non-Windows-only skipped，均退出码0。
- Windows 真实DPAPI保护、持久化账号重启恢复和退出后重新验证集成通过；没有使用真实用户密码。
- 原生构建及下载ZIP解压启动检查通过，图标存在，退出码0；175项CRC通过，47,627,225字节。
- SHA256：70b21220cf0b3870b3cb71d054da5fa7c32a06e2f2a6ec7993019a912031f4ea。
- 新包已放Windows下载目录20261124-login文件，旧包保留；实现与本记录一同本地提交。
