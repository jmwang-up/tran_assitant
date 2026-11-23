"""阅读偏好的默认值、旧配置兼容与持久化。"""

from PySide6.QtCore import QSettings

from translation_assistant.preferences import FONT_SIZES, Preferences


def test_preferences_default_to_system_font_medium_and_no_grammar(tmp_path):
    settings = QSettings(str(tmp_path / "preferences.ini"), QSettings.IniFormat)
    assert Preferences.load(settings) == Preferences()
    assert FONT_SIZES == {"小": 12, "中": 14, "大": 16, "特大": 18}


def test_preferences_roundtrip_preserves_existing_keys(tmp_path):
    path = str(tmp_path / "preferences.ini")
    settings = QSettings(path, QSettings.IniFormat)
    preferences = Preferences("Example Font", "大", True)
    preferences.save(settings)
    settings.sync()
    assert Preferences.load(QSettings(path, QSettings.IniFormat)) == preferences
    assert settings.value("font_family") == "Example Font"
    assert settings.value("font_size") == "大"
    assert settings.value("grammar_enabled", type=bool) is True


def test_preferences_loads_old_keys_without_a_font_family(tmp_path):
    settings = QSettings(str(tmp_path / "preferences.ini"), QSettings.IniFormat)
    settings.setValue("font_size", "特大")
    settings.setValue("grammar_enabled", "false")
    assert Preferences.load(settings) == Preferences("", "特大", False)


def test_invalid_preferences_fall_back_to_safe_defaults(tmp_path):
    settings = QSettings(str(tmp_path / "preferences.ini"), QSettings.IniFormat)
    settings.setValue("font_size", "超大")
    settings.setValue("grammar_enabled", "invalid")
    assert Preferences.load(settings) == Preferences()
