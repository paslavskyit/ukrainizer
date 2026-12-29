# Перевіряє готовий інсталятор: встановлює в тимчасову теку, проганяє там uitest.py і видаляє.
#   powershell -ExecutionPolicy Bypass -File installer\smoke.ps1 -Exe installer\dist\YiGeYe-Studio-Setup-X.Y.Z.exe
# Профіль користувача підмінено, тож скіл і налаштування Studio на цьому комп'ютері не зачіпаються.
#   -Forget  деінсталятор видаляє й налаштування (людину він про це питає)
#   -Quick   без uitest.py
param([Parameter(Mandatory)][string]$Exe, [switch]$Forget, [switch]$Quick, [switch]$AllUsers)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Exe = (Resolve-Path $Exe).Path
$id = [regex]::Match([IO.File]::ReadAllText("$PSScriptRoot\studio.iss"), '(?m)^AppId=\{?(\{[^}]+\}|[^\r\n]+)').Groups[1].Value
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\${id}_is1"
$scope = '/CURRENTUSER'
if ($AllUsers) {
    if ($env:GITHUB_ACTIONS -ne 'true') { throw 'AllUsers is reserved for disposable CI runners' }
    $scope = '/ALLUSERS'
    $key = $key.Replace('HKCU:', 'HKLM:')
}
if (Test-Path $key) { throw "Studio вже встановлено на цьому комп'ютері: перевірка зіпсувала б запис про неї" }
$T = Join-Path ([IO.Path]::GetTempPath()) ('yigeye_smoke_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$app = "$T\Apps\YiGeYe Studio"
if ($AllUsers) { $app = "$T\Program Files\YiGeYe Studio" }
Write-Host "Testing $scope in $app"
New-Item -ItemType Directory "$T\p\Local" -Force | Out-Null
$was = $env:USERPROFILE, $env:LOCALAPPDATA; $env:USERPROFILE = "$T\p"; $env:LOCALAPPDATA = "$T\p\Local"
try {
    $p = Start-Process $Exe -PassThru -Wait -ArgumentList $scope, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/TASKS=""', "/DIR=`"$app`"", "/HOME=`"$T\Мої ігри`""
    if ($p.ExitCode -ne 0) { throw "інсталятор: код $($p.ExitCode)" }
    if (-not (Test-Path "$app\installed.json")) { throw "Unexpected installation path: $app" }
    if ((Test-Path "$app\install-mode.ini") -ne $AllUsers.IsPresent) { throw "Unexpected install mode: $scope" }
    if (-not $Quick) {
        # uitest isolates Studio itself and launches Edge with its own temporary --user-data-dir.
        # Edge still needs the actual Windows profile paths to start its subprocesses.
        $env:USERPROFILE, $env:LOCALAPPDATA = $was
        try {
            & "$app\venv_uk\Scripts\python.exe" -I -X utf8 "$app\tools\uitest.py" | Out-Host
            if ($LASTEXITCODE -ne 0) { throw "uitest.py у встановленій копії: код $LASTEXITCODE" }
        } finally {
            $env:USERPROFILE = "$T\p"; $env:LOCALAPPDATA = "$T\p\Local"
        }
    }
    $u = Start-Process "$app\unins000.exe" -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', "/FORGET=$([int]$Forget.IsPresent)", "/LOG=`"$T\un.log`""
    if (-not $u.WaitForExit(60000)) { throw 'видалення триває понад хвилину' }
    if ($u.ExitCode -ne 0) { throw "Uninstall failed: $($u.ExitCode)" }
    for ($i = 0; $i -lt 20 -and (Test-Path "$app"); $i++) { Start-Sleep -Milliseconds 500 }
    if (Test-Path "$app") { throw "після видалення лишилося: $((Get-ChildItem "$app" -Recurse -File | Select-Object -First 5).FullName)" }
    if (-not (Test-Path "$T\Мої ігри\games")) { throw 'видалення зачепило теку проєктів' }
    # Inno runs a temporary copy after the original uninstaller exits. It owns the log until cleanup ends.
    for ($attempt = 0; ; $attempt++) {
        try {
            $log = [IO.File]::ReadAllText("$T\un.log")
            break
        } catch [IO.IOException] {
            if ($attempt -ge 120) { throw }
            Start-Sleep -Milliseconds 250
        }
    }
    if (-not $log.Contains("$T\Мої ігри")) { throw 'деінсталятор не сказав, де лишилися переклади' }
    if ((Test-Path "$T\p\Local\YiGeYe\studio.json") -eq $Forget.IsPresent) { throw 'налаштування: мають лишитися, а з -Forget — зникнути' }
    'інсталятор: встановлення, робота й видалення — OK'
} finally {
    # після збою посередині: інакше у Windows лишився б запис про встановлену програму, якої вже немає
    if (Test-Path "$app\unins000.exe") { $u = Start-Process "$app\unins000.exe" -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES'; [void]$u.WaitForExit(60000); Start-Sleep 3 }
    $env:USERPROFILE, $env:LOCALAPPDATA = $was; Remove-Item $T -Recurse -Force -ErrorAction SilentlyContinue }
