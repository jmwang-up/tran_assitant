"""Validate and archive a fresh PyInstaller onedir build."""

import argparse
import hashlib
import platform
import struct
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


APP_NAME = "translation_assistant"
ZIP_NAME = "translation_assistant-windows-x64.zip"
README = """英文阅读翻译助手 · Windows x64 便携版

1. 将 ZIP 完整解压到同一个文件夹，保留 _internal 目录。
2. 双击 translation_assistant.exe 打开登录窗口。
3. 新用户可注册本机账号，登录后在设置中配置模型服务。

应用的本机账号、设置和历史记录存放在 Windows 用户目录。
移动程序时保留整个程序文件夹。模型服务需要网络连接及有效凭据。
"""


def validate_build(app_dir: Path) -> None:
    exe = app_dir / f"{APP_NAME}.exe"
    with exe.open("rb") as stream:
        header = stream.read(64)
        if len(header) < 64 or header[:2] != b"MZ":
            raise ValueError(f"Invalid Windows executable: {exe}")
        stream.seek(struct.unpack_from("<I", header, 60)[0])
        if stream.read(6) != b"PE\0\0\x64\x86":
            raise ValueError(f"Expected an x64 PE executable: {exe}")

    runtime = app_dir / "_internal"
    runtime_names = {path.name.lower() for path in runtime.rglob("*") if path.is_file()}
    required = {"qwindows.dll", "_sqlite3.pyd", "sqlite3.dll", "_ssl.pyd",
                "qttexttospeech.pyd", "qt6texttospeech.dll"}
    missing = required - runtime_names
    if missing:
        raise ValueError(f"Missing packaged runtime files: {', '.join(sorted(missing))}")
    if not any(name.startswith("libssl-") and name.endswith(".dll") for name in runtime_names):
        raise ValueError("Missing packaged OpenSSL library")
    if not runtime_names.intersection({"qtexttospeech_sapi.dll", "qtexttospeech_winrt.dll"}):
        raise ValueError("Missing Windows text-to-speech engine")


def create_archive(app_dir: Path, output_dir: Path) -> tuple[Path, Path]:
    validate_build(app_dir)
    build_info = (
        f"Built at: {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n"
        f"System: {platform.platform()}\n"
        f"Python: {platform.python_version()}\n"
        f"PySide6: {version('PySide6')}\n"
        f"PyInstaller: {version('PyInstaller')}\n"
        f"PyInstaller hooks: {version('pyinstaller-hooks-contrib')}\n"
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    archive = output_dir / ZIP_NAME
    checksum = archive.with_suffix(".zip.sha256")
    with TemporaryDirectory(dir=output_dir) as temp_dir:
        pending_archive = Path(temp_dir) / archive.name
        pending_checksum = Path(temp_dir) / checksum.name
        with ZipFile(pending_archive, "w", compression=ZIP_DEFLATED) as bundle:
            bundle.write(app_dir / f"{APP_NAME}.exe", f"{APP_NAME}/{APP_NAME}.exe")
            for path in sorted((app_dir / "_internal").rglob("*")):
                if path.is_file():
                    member = (Path(APP_NAME) / path.relative_to(app_dir)).as_posix()
                    bundle.write(path, member)
            bundle.writestr(f"{APP_NAME}/README.txt", README)
            bundle.writestr(f"{APP_NAME}/build-info.txt", build_info)

        with pending_archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        pending_checksum.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
        pending_archive.replace(archive)
        pending_checksum.replace(checksum)

    return archive, checksum


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app_dir", type=Path, help="fresh PyInstaller onedir output")
    parser.add_argument("output_dir", type=Path, help="directory for ZIP and SHA-256")
    args = parser.parse_args()
    try:
        archive, checksum = create_archive(args.app_dir, args.output_dir)
    except (OSError, ValueError) as exc:
        print(f"Packaging failed: {exc}", file=sys.stderr)
        return 1

    print(archive)
    print(checksum)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
