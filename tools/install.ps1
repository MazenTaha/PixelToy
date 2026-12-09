# Installs Soso as an app for the current user: no admin rights needed.
#
#   powershell -ExecutionPolicy Bypass -File tools\install.ps1             # build if needed, then install
#   powershell -ExecutionPolicy Bypass -File tools\install.ps1 -Rebuild    # always rebuild first
#   powershell -ExecutionPolicy Bypass -File tools\install.ps1 -Uninstall
#
# Copies the exe to %LOCALAPPDATA%\Programs\Soso\Soso.exe and adds Start menu and
# desktop shortcuts. Settings and memory stay in %APPDATA%\PixelToy either way.
param([switch]$Rebuild, [switch]$Uninstall, [switch]$NoDesktop)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $env:LOCALAPPDATA "Programs\Soso"
$exe = Join-Path $dir "Soso.exe"
$links = @((Join-Path ([Environment]::GetFolderPath("Programs")) "Soso.lnk"))
if (-not $NoDesktop) { $links += (Join-Path ([Environment]::GetFolderPath("Desktop")) "Soso.lnk") }
$runKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"

# A running Soso holds the exe open: close it first.
Get-Process -Name "Soso", "PixelToy", "PixelToy-Soso" -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 600

if ($Uninstall) {
    foreach ($l in $links) { Remove-Item $l -ErrorAction SilentlyContinue }
    Remove-ItemProperty $runKey -Name "PixelToy" -ErrorAction SilentlyContinue
    Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
    "Soso uninstalled. Her settings and memory are still in $env:APPDATA\PixelToy."
    return
}

$built = Join-Path $root "dist\PixelToy.exe"
if ($Rebuild -or -not (Test-Path $built)) {
    & (Join-Path $PSScriptRoot "build.ps1")
}
New-Item -ItemType Directory -Force $dir | Out-Null
Copy-Item -Force $built $exe

$shell = New-Object -ComObject WScript.Shell
foreach ($l in $links) {
    $s = $shell.CreateShortcut($l)
    $s.TargetPath = $exe
    $s.WorkingDirectory = $dir
    $s.IconLocation = "$exe,0"
    $s.Description = "Soso, a little desktop plant"
    $s.Save()
}

# If "Start with Windows" is on, point it at the installed copy.
if (Get-ItemProperty $runKey -Name "PixelToy" -ErrorAction SilentlyContinue) {
    Set-ItemProperty $runKey -Name "PixelToy" -Value "`"$exe`""
}

Start-Process $exe
"Installed $exe and opened it. Shortcuts: $($links -join ', ')"
