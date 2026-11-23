# 统一设置与模型发现执行计划

日期：2026-11-23。目标：将字体、字号、语法讲解和模型配置集中到设置窗口；填写 URL 与 Token 后检测模型列表并下拉选择。

## 界面与保存规则

- 主窗口只保留“设置”入口，移除独立字号与语法开关。
- 设置窗口按外观、语法讲解、模型服务分组，保存后立即应用；取消不修改配置。
- 字体使用系统字体列表，字号沿用小/中/大/特大，语法开关沿用现有偏好。
- 没有 API 配置时也可保存外观和语法偏好，语法在模型配置完整后生效。
- 模型列表只通过检测返回，模型下拉不可手工编辑；已有配置可原样沿用，不要求每次打开设置重新检测。
- 修改 URL/Token 后旧列表失效；后台检测的过期结果、关闭后的响应不得修改当前界面。
- 检测只获取列表，不发送翻译或生成请求；获取列表不代表每个模型都支持文本对话。

## 模块与接口

- `preferences.py`：`Preferences(font_family='', font_size='中', grammar_enabled=False)`，使用 QSettings 现有键和新增 font_family；提供 load/save 与 FONT_SIZES。
- `model_discovery.py`：normalize_base_url(value) 与 discover_models(base_url, api_key, timeout, transport=...)；GET 兼容服务的 `/models`，返回排序去重后的模型 ID。
- `ui/settings_dialog.py`：分组、后台检测、模型下拉、统一保存；连接空白时允许仅保存偏好，部分连接配置必须完整有效。
- `ui/main_window.py`、`__main__.py`、`ui/theme.py`：移除分散控件，保存后加载字体/字号/语法；仅模型配置变化时替换客户端，避免修改外观中断翻译。

## 验证

- [x] 后端先红后绿：URL 规范化、认证头、模型列表解析、空列表和错误转换、重定向边界。
- [x] 对话框先红后绿：检测与选择、无 API 保存外观、取消、旧响应隔离、旧配置沿用。
- [x] 主窗口先红后绿：设置集中、字体与字号生效、语法偏好不被未配置状态抹除、只改外观不中断请求。
- [x] 更新既有测试以使用真实的设置入口和偏好，而非保留隐藏的旧控件。
- [x] 隔离配置完成全量回归，检查真实 PySide6 设置窗口截图，更新说明与验收记录。

## 结果

全量回归 261 项通过，进程正常退出。独立审查发现的后台检测退出等待、等价 URL 导致误判连接变化、模态窗口累积与退出清理问题均已修复并添加回归。实际供应商与 Windows 验证范围见 [验收记录](../../acceptance.md)。

协议参考：[Models list](https://developers.openai.com/api/reference/resources/models/methods/list)、[QFontComboBox](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QFontComboBox.html)。
