<# :
@echo off
rem Double-click to set up Goop Launcher on Windows. The PowerShell part below does the work.
setlocal
set "GOOP_ROOT=%~dp0"
set "GOOP_SELF=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText($env:GOOP_SELF))"
exit /b %errorlevel%
#>

# Sets up Goop Launcher: Python (if missing), the two libraries Goop needs,
# a Start menu shortcut, then opens Goop. Safe to run again at any time.
$ErrorActionPreference = "Continue"
$Host.UI.RawUI.WindowTitle = "Goop Launcher setup"

function Fail([string]$message) {
    Write-Host ""
    Write-Host $message -ForegroundColor Red
    if (-not $env:GOOP_NO_LAUNCH) { Read-Host "Press Enter to close" | Out-Null }
    exit 1
}

$root = "$env:GOOP_ROOT".TrimEnd("\")
if (-not $root -or -not (Test-Path -LiteralPath "$root\GoopLauncher.py")) {
    Fail "Put this file in the Goop folder (next to GoopLauncher.py) and run it again."
}

$check = "import sys, tkinter; assert sys.version_info >= (3, 10); print(sys.executable)"

function Test-Python([string]$exe, [string[]]$extra) {
    try {
        $out = & $exe @extra -c $check 2>$null
        $path = ("$out").Trim()
        if ($LASTEXITCODE -eq 0 -and $path -and (Test-Path -LiteralPath $path)) { return $path }
    } catch {}
    return $null
}

function Find-Python {
    $found = Test-Python "py" @("-3")
    if (-not $found) { $found = Test-Python "python" @() }
    if (-not $found) {
        # A Python installed a moment ago isn't on PATH in this window yet.
        $local = Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
                 Sort-Object FullName -Descending
        foreach ($exe in $local) {
            $found = Test-Python $exe.FullName @()
            if ($found) { break }
        }
    }
    return $found
}

Write-Host "Setting up Goop Launcher in $root"
Write-Host ""
$python = Find-Python
if (-not $python) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Installing Python (this takes a minute)..."
        winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
        $python = Find-Python
    }
    if (-not $python) {
        Start-Process "https://www.python.org/downloads/windows/"
        Fail "Install Python 3 from python.org (tick Add python.exe to PATH), then run this file again."
    }
}
Write-Host "Using Python: $python"

Write-Host "Installing the libraries Goop needs..."
& $python -m pip install --upgrade --disable-pip-version-check customtkinter pillow keyring websocket-client
if ($LASTEXITCODE -ne 0) {
    Fail "Couldn't install the libraries Goop needs. Check your internet connection and try again."
}

# Same shortcut as Settings > Launch > Add to Start menu. Written to a file because
# Windows PowerShell mangles double quotes passed to python -c.
$helper = Join-Path $env:TEMP "goop-shortcut.py"
@'
import os, sys
root = os.environ["GOOP_ROOT"].rstrip("\\")
sys.path.insert(0, root)
from goop_app.system import create_windows_shortcut, start_menu_shortcut, windowless_python
problem = create_windows_shortcut(start_menu_shortcut(), windowless_python(), '"' + os.path.join(root, "GoopLauncher.py") + '"',
                                  root, os.path.join(root, "assets", "goop_logo_256.png"))
print(problem or "ok")
'@ | Set-Content -LiteralPath $helper -Encoding UTF8
$env:GOOP_ROOT = $root
$result = ("" + (& $python $helper 2>&1)).Trim()
Remove-Item -LiteralPath $helper -ErrorAction SilentlyContinue
if ($result -eq "ok") {
    Write-Host "Added Goop Launcher to the Start menu."
} else {
    Write-Host "Couldn't add Goop to the Start menu: $result" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "All set!" -ForegroundColor Green
if (-not $env:GOOP_NO_LAUNCH) {
    $pythonw = Join-Path (Split-Path $python) "pythonw.exe"
    if (-not (Test-Path -LiteralPath $pythonw)) { $pythonw = $python }
    Start-Process -FilePath $pythonw -ArgumentList ('"' + "$root\GoopLauncher.py" + '"') -WorkingDirectory $root
    Write-Host "Goop is starting. This window closes by itself."
    Start-Sleep -Seconds 4
}
exit 0
