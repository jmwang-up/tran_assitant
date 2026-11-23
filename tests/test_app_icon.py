"""Check that Qt can render the shared application icon at native sizes."""

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon


def test_application_icon_renders_native_sizes(qapp):
    from translation_assistant.ui.app_icon import application_icon

    icon = application_icon()

    assert isinstance(icon, QIcon)
    assert not icon.isNull()
    sizes = {size.width() for size in icon.availableSizes()}
    assert {16, 32, 48, 256} <= sizes
    for size in (16, 32, 48, 256):
        assert icon.pixmap(QSize(size, size)).size() == QSize(size, size)
