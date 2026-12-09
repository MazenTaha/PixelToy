# Builds dist\PixelToy.exe: one windowed executable with the sprites bundled.
#
#   powershell -ExecutionPolicy Bypass -File tools\build.ps1
#
# Needs Python 3.10+ with Pillow and PyInstaller:  pip install pillow pyinstaller
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    python -m PyInstaller --version | Out-Null
    if (-not (Test-Path "assets\icons\pixeltoy.ico")) { python tools\make_icon.py }
    python -m PyInstaller `
        --noconfirm --clean --onefile --windowed `
        --name PixelToy `
        --icon "$root\assets\icons\pixeltoy.ico" `
        --add-data "$root\assets\companion;assets\companion" `
        --add-data "$root\assets\frames;assets\frames" `
        --add-data "$root\assets\frames.json;assets" `
        --add-data "$root\assets\icons;assets\icons" `
        --exclude-module numpy --exclude-module pytest `
        --workpath build --specpath build --distpath dist `
        PixelToy.pyw
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
    $exe = Get-Item "dist\PixelToy.exe"
    "built {0} ({1:N1} MB)" -f $exe.FullName, ($exe.Length / 1MB)
}
finally {
    Pop-Location
}
