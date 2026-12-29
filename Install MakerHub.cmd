@echo off
setlocal EnableExtensions DisableDelayedExpansion
title MakerHub Setup
set "SOURCE=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
if not defined LOCALAPPDATA goto failed
if /I not "%PROCESSOR_ARCHITECTURE%"=="AMD64" goto unsupported
if not exist "%SOURCE%release\install.py" goto missing
if not exist "%SOURCE%src\makerhub\__main__.py" goto missing
set "MH_HOME=%LOCALAPPDATA%\Programs\MakerHub"
set "MH_UV=%MH_HOME%\uv-0.14.0.exe"
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
set "MH_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
echo.
echo    MakerHub   /   Windows setup
echo.
echo    Installs a private Python 3.14 and MakerHub for this account.
echo    First setup downloads several hundred MB from PyPI and Astral.
echo    Allow 2 GB of free space. You can use the app offline afterwards.
echo    No administrator rights or system Python required.
echo.
echo    Location: "%MH_HOME%"
echo.
"%SystemRoot%\System32\choice.exe" /C YN /M "   Continue with installation"
if errorlevel 3 goto failed
if errorlevel 2 exit /b 0
if not errorlevel 1 exit /b 1
echo.
echo [1/4] Checking the setup tool...
set "MH_URL=https://files.pythonhosted.org/packages/bf/58/06a44d31faa6c149eb8ff52b5f8788a1a7ab49a99600d648c49c96d0f53d/uv-0.14.0-py3-none-win_amd64.whl"
set "MH_WHEEL_SHA=bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3"
set "MH_EXE_SHA=6f6a56ca3972fb9cee588969bb47ae8578c8a19e484eb3cb6bea3aeaca8f4646"
"%MH_PS%" -NoProfile -NonInteractive -Command ^
 "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $dest=$env:MH_UV;" ^
 "if (-not [IO.File]::Exists($dest)) {" ^
 "  [void][IO.Directory]::CreateDirectory($env:MH_HOME); $tmp=[IO.Path]::GetTempFileName();" ^
 "  try { Invoke-WebRequest -UseBasicParsing -Uri $env:MH_URL -OutFile $tmp -TimeoutSec 120;" ^
 "    if ((Get-FileHash -LiteralPath $tmp -Algorithm SHA256).Hash -ne $env:MH_WHEEL_SHA) { throw 'uv download checksum mismatch' };" ^
 "    Add-Type -AssemblyName System.IO.Compression.FileSystem; $zip=[IO.Compression.ZipFile]::OpenRead($tmp);" ^
 "    try { $item=@($zip.Entries.Where({$_.Name -ceq 'uv.exe'})); if ($item.Count -ne 1) { throw 'Unexpected uv archive' }; [IO.Compression.ZipFileExtensions]::ExtractToFile($item[0],$dest,$false) } finally { $zip.Dispose() }" ^
 "  } finally { [IO.File]::Delete($tmp) }" ^
 "}; if ((Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash -ne $env:MH_EXE_SHA) { throw 'Unexpected uv executable. No changes made to that file.' }"
if errorlevel 1 goto failed
echo [2/4] Preparing private Python...
set "MH_PY=%MH_HOME%\runtime\cpython-3.14.11-windows-x86_64-none\python.exe"
if exist "%MH_PY%" goto verifyPython
set "UV_PYTHON_DOWNLOADS_JSON_URL="
set "UV_PYTHON_INSTALL_MIRROR="
set "UV_INSECURE_HOST="
"%MH_UV%" python install 3.14.11 --install-dir "%MH_HOME%\runtime" --no-registry --no-bin --no-config --no-cache
if errorlevel 1 goto failed

:verifyPython
"%MH_PS%" -NoProfile -NonInteractive -Command "if ((Get-FileHash -LiteralPath $env:MH_PY -Algorithm SHA256).Hash -ne '7adb5579b2702a3f23a8f07159d0ac59be303c0bc069d6c1af9139ba4a118a7f') { throw 'Private Python checksum mismatch.' }"
if errorlevel 1 goto failed
"%MH_PY%" -I "%SOURCE%release\install.py"
if errorlevel 1 goto failed
exit /b 0

:unsupported
echo Use Windows 11 x64 for this beta.
goto failed
:missing
echo Extract the entire ZIP into a new local folder before running setup.
:failed
echo.
echo Setup stopped. Check the message above, your internet connection and free space.
echo Keep Windows security protections enabled. You can run setup again.
pause
exit /b 1
