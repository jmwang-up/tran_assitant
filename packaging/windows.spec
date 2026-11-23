# Build the windowed Windows onedir distribution with packaging/build_windows.ps1.
from pathlib import Path

src = Path(SPECPATH).resolve().parent / "src"

a = Analysis(
    [str(src / "translation_assistant" / "__main__.py")],
    pathex=[str(src)],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="translation_assistant",
    console=False,
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="translation_assistant",
    upx=False,
)
