# Builds a standalone Windows executable into dist\HardwareHawk\HardwareHawk.exe
# Usage:  .\build.ps1   (run from the repository root; uses .venv when present)
$ErrorActionPreference = "Stop"
$python = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
& $python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
& $python -m PyInstaller --noconfirm --clean --windowed `
    --name HardwareHawk `
    --icon assets\icon.ico `
    --add-data "hardwarehawk\locales;hardwarehawk\locales" `
    --add-data "hardwarehawk\data;hardwarehawk\data" `
    main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# Trim Chromium payload that HardwareHawk never uses (DevTools, UI translations except EN/PL).
$qt = "dist\HardwareHawk\_internal\PySide6"
Remove-Item "$qt\resources\qtwebengine_devtools_resources*.pak" -ErrorAction SilentlyContinue
Get-ChildItem "$qt\translations\qtwebengine_locales\*.pak" -ErrorAction SilentlyContinue |
    Where-Object { $_.BaseName -notin @("en-US", "pl") } | Remove-Item

Compress-Archive -Path dist\HardwareHawk\* -DestinationPath dist\HardwareHawk-windows-x64.zip -Force
Write-Host "Done -> dist\HardwareHawk\HardwareHawk.exe and dist\HardwareHawk-windows-x64.zip"
