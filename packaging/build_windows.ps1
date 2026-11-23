param(
    [string]$Python
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot

function Invoke-CheckedPython {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable exited with code $LASTEXITCODE."
    }
}

$PythonSelector = @()
if (-not $Python) {
    $Python = "py"
    $PythonSelector = @("-3.12-64")
}

$CheckPython = "import platform, struct, sys; sys.exit(0 if sys.platform == 'win32' and sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8 and platform.machine().upper() == 'AMD64' else 'Windows Python 3.12 x64 is required.')"
Invoke-CheckedPython $Python ($PythonSelector + @("-I", "-c", $CheckPython))

$BuildRoot = Join-Path $ProjectRoot (".build/windows-" + [guid]::NewGuid().ToString("N"))
$Venv = Join-Path $BuildRoot "venv"
$BuildPython = Join-Path $Venv "Scripts/python.exe"
$WorkPath = Join-Path $BuildRoot "work"
$DistPath = Join-Path $BuildRoot "dist"
$OutputPath = Join-Path $ProjectRoot "dist"

New-Item -ItemType Directory -Path $BuildRoot -Force | Out-Null
try {
    Invoke-CheckedPython $Python ($PythonSelector + @("-I", "-m", "venv", $Venv))
    Invoke-CheckedPython $BuildPython @(
        "-I", "-m", "pip", "install", "-r", (Join-Path $PSScriptRoot "requirements-windows.txt")
    )
    Invoke-CheckedPython $BuildPython @(
        "-I", "-m", "PyInstaller", "--noconfirm", "--clean",
        "--workpath", $WorkPath, "--distpath", $DistPath, (Join-Path $PSScriptRoot "windows.spec")
    )
    Invoke-CheckedPython $BuildPython @(
        "-I", (Join-Path $PSScriptRoot "create_portable_zip.py"),
        (Join-Path $DistPath "translation_assistant"), $OutputPath
    )
}
finally {
    Remove-Item -LiteralPath $BuildRoot -Recurse -Force
}
