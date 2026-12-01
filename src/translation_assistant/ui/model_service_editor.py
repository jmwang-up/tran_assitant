"""模型服务编辑详情；全部控件都对应当前选中的真实服务草稿。"""

from PySide6.QtCore import Qt

from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLineEdit, QListWidget, QPushButton,
    QVBoxLayout, QWidget,
)

from translation_assistant.ui.settings_sections import (
    CollapsibleSection, form_layout, text_label,
)


class ModelServiceEditor(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("model-service-editor")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.service_name_edit = QLineEdit()
        self.service_name_edit.setObjectName("service-name-edit")
        self.service_name_edit.setPlaceholderText("为服务起一个名字")
        name_form = form_layout()
        name_form.addRow(text_label("服务名称"), self.service_name_edit)
        layout.addLayout(name_form)

        self.connection_section = CollapsibleSection("连接配置", "service-connection-section")
        form = form_layout()
        self.base_url_edit = QLineEdit()
        self.base_url_edit.setObjectName("base-url-edit")
        self.base_url_edit.setPlaceholderText("https://api.example.com/v1")
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setObjectName("api-key-edit")
        self.api_key_edit.setPlaceholderText("填写 API Token")
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        form.addRow(text_label("服务地址"), self.base_url_edit)
        form.addRow(text_label("API Token"), self.api_key_edit)
        self.connection_section.content_layout.addLayout(form)
        self.detect_button = QPushButton("检测模型")
        self.detect_button.setObjectName("detect-models-button")
        self.model_combo = QComboBox()
        self.model_combo.setObjectName("model-combo")
        self.model_combo.setEditable(False)
        self.model_combo.setPlaceholderText("选择模型后设为当前使用")
        self.model_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model_combo.setMinimumContentsLength(12)
        self.add_model_button = QPushButton("添加模型")
        self.add_model_button.setObjectName("add-model-button")
        candidate = QHBoxLayout()
        candidate.addWidget(self.detect_button)
        candidate.addWidget(self.model_combo, 1)
        candidate.addWidget(self.add_model_button)
        self.connection_section.content_layout.addLayout(candidate)
        self.status_label = text_label("", "model-discovery-status")
        self.connection_section.content_layout.addWidget(self.status_label)
        layout.addWidget(self.connection_section)

        self.models_section = CollapsibleSection("已注册模型", "registered-models-section")
        self.models_section.content_layout.addWidget(text_label(
            "上方选中的模型可直接设为当前使用，会自动加入此列表；点击保存后应用。"
        ))
        self.registered_models_list = QListWidget()
        self.registered_models_list.setObjectName("registered-models-list")
        self.registered_models_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.registered_models_list.setTextElideMode(Qt.ElideRight)
        self.registered_models_list.setMinimumHeight(76)
        self.registered_models_list.setMaximumHeight(86)
        self.models_section.content_layout.addWidget(self.registered_models_list)
        self.use_model_button = QPushButton("设为当前使用")
        self.use_model_button.setObjectName("use-model-button")
        self.trial_button = QPushButton("试译样句")
        self.trial_button.setObjectName("trial-model-button")
        self.trial_button.setToolTip("用所选模型翻译一条固定样句，服务可能按一次请求计费")
        self.trial_label = text_label("", "trial-model-status")
        self.remove_model_button = QPushButton("移除模型")
        self.remove_model_button.setObjectName("remove-model-button")
        registered_actions = QHBoxLayout()
        registered_actions.addWidget(self.use_model_button)
        registered_actions.addWidget(self.trial_button)
        registered_actions.addStretch(1)
        registered_actions.addWidget(self.remove_model_button)
        self.models_section.content_layout.addLayout(registered_actions)
        self.models_section.content_layout.addWidget(self.trial_label)
        layout.addWidget(self.models_section)

        self.advanced_section = CollapsibleSection("高级设置", "service-advanced-section", expanded=False)
        advanced = form_layout()
        self.timeout_edit = QLineEdit()
        self.timeout_edit.setObjectName("timeout-edit")
        self.timeout_edit.setPlaceholderText("30")
        advanced.addRow(text_label("超时（秒）"), self.timeout_edit)
        self.advanced_section.content_layout.addLayout(advanced)
        layout.addWidget(self.advanced_section)
