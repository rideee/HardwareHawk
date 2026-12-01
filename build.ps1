# Builds a standalone Windows executable into dist\HardwareHawk\HardwareHawk.exe
# Usage:  .\build.ps1   (run from the repository root with the virtualenv activated)
$ErrorActionPreference = "Stop"
python -m pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean --windowed `
    --name HardwareHawk `
    --icon assets\icon.ico `
    --add-data "hardwarehawk\locales;hardwarehawk\locales" `
    --add-data "hardwarehawk\data;hardwarehawk\data" `
    main.py

# Trim Chromium payload that HardwareHawk never uses (DevTools, UI translations except EN/PL).
$qt = "dist\HardwareHawk\_internal\PySide6"
Remove-Item "$qt\resources\qtwebengine_devtools_resources*.pak" -ErrorAction SilentlyContinue
Get-ChildItem "$qt\translations\qtwebengine_locales\*.pak" -ErrorAction SilentlyContinue |
    Where-Object { $_.BaseName -notin @("en-US", "pl") } | Remove-Item

Compress-Archive -Path dist\HardwareHawk\* -DestinationPath dist\HardwareHawk-windows-x64.zip -Force
Write-Host "Done -> dist\HardwareHawk\HardwareHawk.exe and dist\HardwareHawk-windows-x64.zip"
