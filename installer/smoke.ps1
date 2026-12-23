# Перевіряє готовий інсталятор: встановлює в тимчасову теку, проганяє там uitest.py і видаляє.
#   powershell -ExecutionPolicy Bypass -File installer\smoke.ps1 -Exe installer\dist\YiGeYe-Studio-Setup-X.Y.Z.exe
# Профіль користувача підмінено, тож скіл і налаштування Studio на цьому комп'ютері не зачіпаються.
param([Parameter(Mandatory)][string]$Exe)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Exe = (Resolve-Path $Exe).Path
$id = [regex]::Match([IO.File]::ReadAllText("$PSScriptRoot\studio.iss"), '(?m)^AppId=\{?(\{[^}]+\}|[^\r\n]+)').Groups[1].Value
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\${id}_is1"
if (Test-Path $key) { throw "Studio вже встановлено на цьому комп'ютері: перевірка зіпсувала б запис про неї" }
$T = Join-Path ([IO.Path]::GetTempPath()) ('yigeye_smoke_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory "$T\p\Local" -Force | Out-Null
$was = $env:USERPROFILE, $env:LOCALAPPDATA; $env:USERPROFILE = "$T\p"; $env:LOCALAPPDATA = "$T\p\Local"
try {
    $p = Start-Process $Exe -PassThru -Wait -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/TASKS=""', "/DIR=`"$T\app`"", "/HOME=`"$T\home`""
    if ($p.ExitCode -ne 0) { throw "інсталятор: код $($p.ExitCode)" }
    & "$T\app\venv_uk\Scripts\python.exe" -I "$T\app\tools\uitest.py" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "uitest.py у встановленій копії: код $LASTEXITCODE" }
    $u = Start-Process "$T\app\unins000.exe" -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES'
    if (-not $u.WaitForExit(60000)) { throw 'видалення триває понад хвилину' }
    for ($i = 0; $i -lt 20 -and (Test-Path "$T\app"); $i++) { Start-Sleep -Milliseconds 500 }
    if (Test-Path "$T\app") { throw "після видалення лишилося: $((Get-ChildItem "$T\app" -Recurse -File | Select-Object -First 5).FullName)" }
    if (-not (Test-Path "$T\home")) { throw 'видалення зачепило теку проєктів' }
    'інсталятор: встановлення, робота й видалення — OK'
} finally { $env:USERPROFILE, $env:LOCALAPPDATA = $was; Remove-Item $T -Recurse -Force -ErrorAction SilentlyContinue }
