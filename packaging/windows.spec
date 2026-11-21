# PyInstaller 打包配置：Windows 英文阅读翻译助手。
#
# 在 Windows 上构建（需已安装 PyInstaller 与项目依赖）：
#   pyinstaller packaging/windows.spec
#
# 产物为窗口化可执行程序 translation_assistant.exe（无控制台窗口）。
# 本文件是打包配置，与 docs/spec.md（执行规格）用途不同。

block_cipher = None

a = Analysis(
    ['src/translation_assistant/__main__.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'translation_assistant',
        'translation_assistant.ui',
        'translation_assistant.ui.main_window',
        'translation_assistant.ui.result_view',
        'translation_assistant.ui.task_runner',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='translation_assistant',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # 窗口化应用，不显示控制台
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='translation_assistant',
)
