# Build the windowed Windows onedir distribution with packaging/build_windows.ps1.
from pathlib import Path

src = Path(SPECPATH).resolve().parent / "src"
icon = src / "translation_assistant" / "ui" / "application.ico"

a = Analysis(
    [str(src / "translation_assistant" / "__main__.py")],
    pathex=[str(src)],
    datas=[(str(icon), "translation_assistant/ui"),
           (str(src / "translation_assistant" / "data"), "translation_assistant/data")],
)
# The speech hook collects every engine, including Qt's synthetic test voice.
a.binaries = [entry for entry in a.binaries if not entry[0].lower().endswith("qtexttospeech_mock.dll")]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="translation_assistant",
    console=False,
    upx=False,
    icon=str(icon),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="translation_assistant",
    upx=False,
)
