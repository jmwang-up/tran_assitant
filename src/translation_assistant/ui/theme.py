"""Desktop reading surfaces and control styling."""


def stylesheet(font_px: int, font_family: str = "") -> str:
    family = font_family.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ").replace("\r", " ")
    families = f"'{family}', 'Segoe UI', 'Microsoft YaHei', sans-serif" if family else "'Segoe UI', 'Microsoft YaHei', sans-serif"
    return f"""
    QMainWindow, QDialog, QWidget#app-background {{ background: #f4f6fa; color: #1e293b; }}
    QWidget {{ font-family: {families}; }}
    QLabel, QPlainTextEdit, QLineEdit, QTextEdit, QToolButton,
    QPushButton, QCheckBox, QComboBox, QDateEdit, QListWidget {{ font-size: {font_px}px; color: #1e293b; }}
    QLabel {{ background: transparent; }}
    QLabel#brand-title {{ font-size: 19px; font-weight: 600; }}
    QLabel#brand-subtitle, QLabel#source-hint, QLabel#character-count {{ color: #64748b; font-size: 12px; }}
    QLabel#brand-mark {{ background: #2563eb; color: white; border-radius: 10px; font-size: 22px; font-weight: 600; }}
    QLabel#source-title {{ font-weight: 600; }}
    QLabel#section-title {{ font-weight: 600; color: #334155; }}
    QLabel#reading-stage-title {{ color: #526780; }}
    QLabel[readingRole="core"] {{ color: #193f72; background: #edf4fe; border-radius: 6px; padding: 8px; }}
    QLabel[readingRole="link"] {{ color: #205c99; }}
    QLabel[readingRole="relationship"] {{ color: #254963; background: #f1f6f8; border-radius: 5px; padding: 6px; }}
    QLabel#notes-label, QLabel#placeholder-label, QLabel#grammar-state-label {{ color: #64748b; }}
    QTextEdit#translation-label, QPlainTextEdit#source-input {{ font-size: {font_px + 3}px; }}
    QLabel#status-label {{ color: #526780; }}
    QLabel#config-hint, QLabel#sample-badge {{ background: #fff4e5; color: #92520f; border-radius: 6px; padding: 8px 12px; }}
    QFrame#source-panel, QFrame#result-panel {{ background: white; border: 1px solid #dfe5ee; border-radius: 12px; }}
    QPlainTextEdit, QTextEdit, QLineEdit {{ background: white; border: 1px solid #dbe3ed; border-radius: 7px; padding: 10px; selection-background-color: #dbeafe; selection-color: #1e3a8a; }}
    QPlainTextEdit#source-input {{ border: none; padding: 4px; }}
    QTextEdit#translation-label {{ background: transparent; border: none; padding: 0; }}
    QPlainTextEdit:focus, QTextEdit:focus, QLineEdit:focus {{ border-color: #6b9df7; }}
    QPushButton, QToolButton {{ background: white; border: 1px solid #dce3ed; border-radius: 7px; padding: 7px 12px; }}
    QPushButton:hover, QToolButton:hover {{ background: #eff5ff; border-color: #b7cfff; }}
    QPushButton:pressed, QToolButton:pressed {{ background: #e1ecff; }}
    QPushButton:disabled, QToolButton:disabled {{ color: #94a3b8; background: #f5f7fa; border-color: #e6eaf0; }}
    QPushButton#submit-button {{ background: #2563eb; color: white; border: 1px solid #2563eb; padding: 9px 24px; font-weight: 600; }}
    QPushButton#submit-button:hover {{ background: #1d4ed8; }}
    QPushButton#source-clear, QPushButton#source-paste {{ padding: 5px 10px; }}
    QComboBox {{ background: white; border: 1px solid #dce3ed; border-radius: 6px; padding: 5px 9px; min-width: 46px; }}
    QDateEdit {{ background: white; border: 1px solid #dce3ed; border-radius: 6px; padding: 5px 7px; }}
    QComboBox QAbstractItemView {{ background: white; color: #1e293b; selection-background-color: #e6efff; selection-color: #1e3a8a; }}
    QCheckBox {{ spacing: 7px; padding: 4px; }}
    QGroupBox {{ background: white; color: #334155; border: 1px solid #dfe5ee; border-radius: 9px; margin-top: 12px; padding: 0; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 5px; }}
    QPushButton#save-button {{ background: #2563eb; color: white; border-color: #2563eb; font-weight: 600; }}
    QPushButton#save-button:hover {{ background: #1d4ed8; }}
    QPushButton#use-model-button {{ background: #2563eb; color: white; border-color: #2563eb; }}
    QPushButton#use-model-button:hover {{ background: #1d4ed8; }}
    QPushButton#use-model-button:disabled {{ color: #94a3b8; background: #f5f7fa; border-color: #e6eaf0; }}
    QListWidget#settings-navigation {{ background: #eef2f8; border: none; border-radius: 9px; padding: 6px; outline: 0; }}
    QListWidget#settings-navigation::item {{ padding: 12px 10px; margin: 2px; border-radius: 6px; }}
    QListWidget#settings-navigation::item:selected {{ background: #dfeaff; color: #1d4ed8; }}
    QListWidget#settings-navigation::item:hover {{ background: #e8eff9; }}
    QListWidget#service-list, QListWidget#registered-models-list {{ background: white; border: 1px solid #dfe5ee; border-radius: 8px; padding: 4px; }}
    QListWidget#service-list::item, QListWidget#registered-models-list::item {{ padding: 10px 8px; margin: 2px; border-radius: 5px; }}
    QListWidget#registered-models-list::item {{ padding: 7px 8px; margin: 1px 2px; }}
    QListWidget#history-entries, QListWidget#history-reports {{ background: white; border: 1px solid #dfe5ee; border-radius: 8px; padding: 4px; outline: 0; }}
    QListWidget#history-entries::item, QListWidget#history-reports::item {{ padding: 9px 7px; margin: 1px; border-radius: 5px; }}
    QListWidget#history-entries::item:selected, QListWidget#history-reports::item:selected {{ background: #e6efff; color: #1e40af; }}
    QListWidget#service-list::item:selected, QListWidget#registered-models-list::item:selected {{ background: #e6efff; color: #1e40af; }}
    QToolButton#settings-section-toggle {{ text-align: left; background: white; border-color: #dfe5ee; font-weight: 600; padding: 11px 12px; }}
    QWidget#settings-section-content {{ background: white; border-radius: 7px; }}
    QLabel#active-model-label {{ color: #1d4ed8; background: #eaf1ff; border-radius: 6px; padding: 9px 12px; }}
    QTabWidget::pane {{ border: none; background: white; }}
    QTabBar::tab {{ background: transparent; color: #64748b; border: none; border-bottom: 2px solid transparent; padding: 10px 16px; font-size: {font_px}px; }}
    QTabBar::tab:selected {{ color: #2563eb; border-bottom: 2px solid #2563eb; font-weight: 600; }}
    QTabBar::tab:hover {{ background: #f5f8fe; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: white; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px 0; }}
    QScrollBar::handle:vertical {{ background: #cbd5e1; border-radius: 4px; min-height: 28px; }}
    QScrollBar::handle:vertical:hover {{ background: #94a3b8; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; border: none; background: transparent; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QSplitter::handle {{ background: transparent; }}
    QSplitter::handle:hover {{ background: #e3ebf8; border-radius: 4px; }}
    QProgressBar {{ border: none; border-radius: 2px; background: #e5edf8; min-height: 3px; max-height: 3px; }}
    QProgressBar::chunk {{ background: #3b82f6; border-radius: 2px; }}
    QToolTip {{ background: #1e293b; color: white; border: none; padding: 6px; }}
    """
