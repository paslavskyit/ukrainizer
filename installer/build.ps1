# Збирає інсталятор ЇҐЄ Studio: installer\dist\YiGeYe-Studio-Setup-<версія>.exe
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1 [-Release] [-Fast]
# Потрібні: venv_uk (setup.bat) з Python тієї ж версії X.Y, що й $PyVersion, та Inno Setup 6 (winget install JRSoftware.InnoSetup).
# Версія — найвищий розділ CHANGELOG.md. У збірку йдуть лише файли з git (і нові, ще не додані), тож проєкти ігор туди не потраплять.
#   -Release  відмовитися, якщо є незакомічені зміни в інструментах
#   -Fast     слабке стиснення: для перевірки самого інсталятора
param([switch]$Release, [switch]$Fast, [string]$Releases = 'paslavskyit/yigeye-studio')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Here = $PSScriptRoot; $Root = Split-Path $Here; $Build = Join-Path $Here 'build'; $App = Join-Path $Build 'app'; $Dist = Join-Path $Here 'dist'
$VenvPy = Join-Path $Root 'venv_uk\Scripts\python.exe'
$PyVersion = '3.14.7'; $PySha256 = 'D297E5FF019966817AD8502465176139F2D3D840FA4ED84B13BED399A6AB1F15'
$Utf8 = New-Object Text.UTF8Encoding $false
function Step($t) { Write-Host "== $t" -ForegroundColor Cyan }
function Done($what) { if ($LASTEXITCODE -ne 0) { throw "$what (код $LASTEXITCODE)" } }

$Iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw 'немає Inno Setup 6: winget install -e --id JRSoftware.InnoSetup' }
$Version = [regex]::Match([IO.File]::ReadAllText("$Root\CHANGELOG.md"), '(?m)^## (\d+(?:\.\d+)+)').Groups[1].Value
$Parts = @('skill', 'studio', 'tools', 'dicts', 'CHANGELOG.md', 'requirements.txt')
if ($Release -and (git -C $Root status --porcelain -- $Parts installer ':!skill/references/quota.json')) { throw 'є незакомічені зміни в інструментах: закомітьте їх або збирайте без -Release' }

Step "ЇҐЄ Studio ${Version}: файли програми"
if (Test-Path $App) { Remove-Item $App -Recurse -Force }
New-Item -ItemType Directory -Force $App, $Dist | Out-Null
$files = git -C $Root -c core.quotepath=off ls-files --cached --others --exclude-standard -- $Parts; Done 'git ls-files'
foreach ($f in $files) {
    $src = Join-Path $Root $f; if (-not (Test-Path -LiteralPath $src)) { continue }
    $dst = Join-Path $App $f; New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null; Copy-Item -LiteralPath $src $dst
}
# Виміри лімітів — лише закомічені: робоча копія містить особисті витрати автора
git -C $Root checkout-index -f "--prefix=$($App -replace '\\', '/')/" -- skill/references/quota.json; Done 'quota.json'
& (Join-Path $Root 'studio\shell\build.ps1') | Out-Host
New-Item -ItemType Directory -Force "$App\studio\shell\bin" | Out-Null
Copy-Item "$Root\studio\shell\bin\StudioShell.exe", "$Root\studio\shell\bin\*.dll" "$App\studio\shell\bin"
[IO.File]::WriteAllText("$App\installed.json", "{`"version`": `"$Version`", `"releases`": `"$Releases`"}", $Utf8)

Step "Python $PyVersion з пакетами"
$zip = Join-Path $Build "python-$PyVersion-embed-amd64.zip"
if (-not (Test-Path $zip)) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-embed-amd64.zip" -OutFile $zip -UseBasicParsing
}
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $PySha256) { Remove-Item $zip; throw 'архів Python не той (SHA-256 не збігається)' }
$short = ($PyVersion -split '\.')[0..1] -join '.'
$mine = & $VenvPy -c "import sys; print('%d.%d' % sys.version_info[:2])"
if ($mine -ne $short) { throw "venv_uk на Python $mine, а в інсталятор іде ${short}: пакети не підійдуть" }
# The same place as in a clone: every path in the skill's instructions (venv_uk\Scripts\python.exe) stays true
$PyDir = "$App\venv_uk\Scripts"; $Site = "$PyDir\Lib\site-packages"
New-Item -ItemType Directory -Force $PyDir | Out-Null
Expand-Archive $zip $PyDir -Force
$pth = "python$($short -replace '\.', '')"
[IO.File]::WriteAllText("$PyDir\$pth._pth", "$pth.zip`r`n.`r`nLib\site-packages`r`nimport site`r`n", $Utf8)
& $VenvPy -m pip install --disable-pip-version-check -q --only-binary=:all: --no-binary=tpk_ar --no-compile --target $Site -r "$Root\requirements.txt" pip; Done 'pip'
Get-ChildItem $Site -Directory -Filter 'pymorphy3_dicts_ru*' | Remove-Item -Recurse -Force        # лише ВЕСУМ
Remove-Item "$Site\bin" -Recurse -Force -ErrorAction SilentlyContinue                               # .exe-запускачі з шляхами цього комп'ютера
# FMOD — закрита бібліотека звуку, поширювати її не можна, а UnityPy вантажить її під час імпорту: на її місці — заглушка
Remove-Item "$Site\fmod_toolkit", "$Site\pyfmodex", "$Site\fmod_toolkit-*.dist-info", "$Site\pyfmodex-*.dist-info" -Recurse -Force
New-Item -ItemType Directory "$Site\fmod_toolkit" | Out-Null
[IO.File]::WriteAllText("$Site\fmod_toolkit\__init__.py", "def raw_to_wav(*a, **k):`n    raise RuntimeError('ЇҐЄ Studio не має бібліотеки FMOD (закрита ліцензія): звук з ігор на Unity не розпаковується')`n`n`nget_pyfmodex_system_instance = sound_to_wav = subsound_to_wav = raw_to_wav`n", $Utf8)
# UnityPy потребує msvcp140.dll, якої може не бути на чистій Windows; numpy везе свою копію під іншою назвою
$cpp = Get-ChildItem "$Site\numpy.libs\msvcp140-*.dll" | Select-Object -First 1
if (-not $cpp) { throw 'numpy.libs без msvcp140: UnityPy не працюватиме на чистій Windows' }
Copy-Item $cpp.FullName "$PyDir\msvcp140.dll"
& $VenvPy -I (Join-Path $Here 'licenses.py') $App; Done 'licenses.py'

Step 'Перевірка зібраного'
& "$PyDir\python.exe" -I (Join-Path $Here 'verify.py') $App; Done 'verify.py'
Get-ChildItem $App -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

Step 'Інсталятор'
$opt = @('/Q', "/DVersion=$Version", "/DSrc=$App", "/DOut=$Dist"); if ($Fast) { $opt += '/DFast' }
& $Iscc @opt (Join-Path $Here 'studio.iss'); Done 'ISCC'
$exe = Get-Item "$Dist\YiGeYe-Studio-Setup-$Version.exe"
"{0}  {1:N0} МБ`nSHA-256 {2}" -f $exe.FullName, ($exe.Length / 1MB), (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
