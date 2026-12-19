# ЇҐЄ Studio і скіл ukrainizer — встановлення на цьому комп'ютері.
# Запуск: подвійний клік по setup.bat (або: powershell -ExecutionPolicy Bypass -File setup.ps1)
# Що робить:
#   1) створює середовище Python venv_uk і ставить пакети з requirements.txt;
#   2) підключає скіл до Claude Code: %USERPROFILE%\.claude\skills\ukrainizer -> посилання на теку skill\ цього репо
#      (стара окрема копія скіла, якщо була, переноситься в %USERPROFILE%\.claude\ukrainizer-skill-backup-<дата>);
#   3) pyright для плагіна pyright-lsp (якщо є Node.js);
#   4) збирає вікно Studio з акрилом Windows 11 (studio\shell\build.ps1);
#   5) якщо немає Python чи Claude Code — пропонує їх встановити;
#   6) з -LocalModel ставить Ollama й модель для перекладу на цьому комп'ютері (те саме робить кнопка в Studio);
#   7) перевіряє все разом (tools\check_env.py).
# Повторний запуск безпечний: лише доставляє те, чого бракує.
# Параметри: -Yes — на всі запитання «так», крім локальної моделі; -LocalModel — поставити ще й Ollama з моделлю (≈ 9 ГБ).
param([switch]$NoSkillLink, [switch]$Yes, [switch]$LocalModel)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Root   = $PSScriptRoot
$Venv   = Join-Path $Root 'venv_uk'
$Py     = Join-Path $Venv 'Scripts\python.exe'
$Skill  = Join-Path $Root 'skill'
$Skills = Join-Path $env:USERPROFILE '.claude\skills'
$Link   = Join-Path $Skills 'ukrainizer'

function Step($t) { Write-Host "`n== $t" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "   OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "   !!  $t" -ForegroundColor Yellow }
function Fail($t) { Write-Host "   XX  $t" -ForegroundColor Red; exit 1 }

Write-Host "ЇҐЄ Studio: встановлення в $Root"
if ($Root -ne 'D:\UKRAINIZER') {
    Warn "Інструкції скіла посилаються на D:\UKRAINIZER (venv_uk, словники, проєкти). Найкраще, щоб репо лежало саме там."
}

# Запитання «так/ні»; Enter — «так». Без консолі (автоматичний запуск) — «ні».
function Ask($q) {
    if ($Yes) { return $true }
    if ([Console]::IsInputRedirected) { return $false }
    try { $a = Read-Host "   ??  $q [Enter — так, n — ні]" } catch { return $false }
    return ($a -notmatch '^\s*(n|no|н|ні)\s*$')
}

# ---------------------------------------------------------------- 1. Python + venv_uk
Step 'Python і середовище venv_uk'

# Повертає @('3.14', $true/$false — чи це free-threaded збірка «3.14t») або $null, якщо Python не запускається.
# Free-threaded збірки не годяться: для них немає готових пакетів (pycryptodome тощо), pip пробує компілювати й падає.
function Probe-Python($exe, $rest) {
    $out = $null
    try {
        $out = & $exe @rest -c "import sys, sysconfig; print('%d.%d %d' % (sys.version_info[0], sys.version_info[1], bool(sysconfig.get_config_var('Py_GIL_DISABLED'))))" 2>$null
    } catch { }
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    $parts = "$out".Trim().Split(' ')
    return @($parts[0], ($parts[1] -eq '1'))
}

if (Test-Path $Py) {
    $p = Probe-Python $Py @()
    if (-not $p -or $p[1]) {
        Warn "наявне venv_uk зроблене на free-threaded Python або пошкоджене — створюю заново"
        Remove-Item -Recurse -Force -LiteralPath $Venv
    }
}

# Python, який годиться для venv_uk: @('py', '-3.14') тощо або $null
function Find-Python {
    # Спершу python з PATH, потім конкретні версії через лаунчер py (саме «py -3» може обрати 3.14t)
    $cands = @(@('python'), @('py', '-3.14'), @('py', '-3.13'), @('py', '-3.12'), @('py', '-3.11'), @('py', '-3'))
    # Щойно встановлений Python ще не видно в PATH цього вікна
    foreach ($d in @("$env:LOCALAPPDATA\Programs\Python", $env:ProgramFiles)) {
        Get-ChildItem -Path $d -Filter 'Python3*' -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending |
            ForEach-Object { $cands += , @((Join-Path $_.FullName 'python.exe')) }
    }
    foreach ($cand in $cands) {
        if (-not (Get-Command $cand[0] -ErrorAction SilentlyContinue)) { continue }
        $exe = $cand[0]; $rest = @($cand | Select-Object -Skip 1)
        $p = Probe-Python $exe $rest
        if (-not $p) { continue }
        if ([version]$p[0] -lt [version]'3.11') { Warn "$($cand -join ' '): Python $($p[0]) — застарий, потрібен 3.11 або новіший"; continue }
        if ($p[1]) { Warn "$($cand -join ' '): Python $($p[0]) free-threaded — пропускаю"; continue }
        return , $cand
    }
    return $null
}

if (-not (Test-Path $Py)) {
    $base = Find-Python
    if (-not $base -and (Get-Command winget -ErrorAction SilentlyContinue) -and (Ask 'Python 3.11+ не знайдено. Встановити Python 3.14 через winget?')) {
        winget install -e --id Python.Python.3.14 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Host
        $base = Find-Python
    }
    if (-not $base) {
        Fail "Звичайний Python 3.11+ не знайдено. Встановіть з https://www.python.org/downloads/ (позначте «Add python.exe to PATH») і запустіть setup.bat ще раз."
    }
    $base = @($base); $exe = $base[0]; $rest = @($base | Select-Object -Skip 1)
    & $exe @rest -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Fail 'Не вдалося створити venv_uk.' }
    Ok "створено $Venv"
} else {
    Ok "вже є $Venv"
}

& $Py -m pip install --disable-pip-version-check -q -r (Join-Path $Root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Fail 'pip не зміг встановити пакети з requirements.txt (див. повідомлення вище).' }
Ok 'пакети з requirements.txt встановлено'
# pymorphy3 тягне за собою російський словник; його свідомо прибираємо — завжди MorphAnalyzer(lang='uk')
$hasRu = & $Py -I -c "import importlib.util as u; print(u.find_spec('pymorphy3_dicts_ru') is not None)"
if ($hasRu -eq 'True') {
    & $Py -m pip uninstall --disable-pip-version-check -y -q pymorphy3-dicts-ru
    Ok 'російський словник pymorphy3-dicts-ru прибрано (лише ВЕСУМ)'
}

# ---------------------------------------------------------------- 2. скіл у Claude Code
Step 'Скіл ukrainizer для Claude Code'
if ($NoSkillLink) {
    Warn 'пропущено (-NoSkillLink)'
} else {
    New-Item -ItemType Directory -Force $Skills | Out-Null
    $item = Get-Item -LiteralPath $Link -Force -ErrorAction SilentlyContinue
    $linked = $false
    if ($item) {
        if ($item.LinkType) {
            $target = [IO.Path]::GetFullPath(@($item.Target)[0]).TrimEnd('\')
            if ($target -ieq [IO.Path]::GetFullPath($Skill).TrimEnd('\')) {
                $linked = $true
                Ok "вже підключено: $Link -> $Skill"
            } else {
                # rmdir прибирає лише саме посилання, а не теку, на яку воно вказує
                cmd /c rmdir "$Link"
                Warn "старе посилання на $target прибрано"
            }
        } else {
            $backup = Join-Path $env:USERPROFILE (".claude\ukrainizer-skill-backup-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
            Move-Item -LiteralPath $Link -Destination $backup
            Warn "окрема копія скіла перенесена в $backup (якщо там були свіжі правки — перенесіть їх у $Skill)"
        }
    }
    if (-not $linked) {
        cmd /c mklink /J "$Link" "$Skill" | Out-Null
        if ($LASTEXITCODE -ne 0) { Fail "Не вдалося створити посилання $Link" }
        Ok "підключено: $Link -> $Skill"
    }
}

# ---------------------------------------------------------------- 3. pyright для плагіна pyright-lsp (потрібен Node.js)
Step 'Pyright — перевірка Python-коду для Claude Code'
if (Get-Command pyright-langserver -ErrorAction SilentlyContinue) {
    Ok 'вже є'
} elseif (Get-Command npm -ErrorAction SilentlyContinue) {
    npm install -g pyright --silent
    if ($LASTEXITCODE -eq 0) { Ok 'встановлено через npm' } else { Warn 'npm не зміг встановити pyright — плагін pyright-lsp просто не працюватиме' }
} else {
    Warn 'немає Node.js — пропущено (pyright потрібен лише тим, хто змінює код Studio чи скіла)'
}

# ---------------------------------------------------------------- 4. вікно Studio (C#, акрил Windows 11)
Step 'Вікно ЇҐЄ Studio з акрилом Windows 11'
try { Ok (& (Join-Path $Root 'studio\shell\build.ps1')) }
catch { Warn "не зібрано ($($_.Exception.Message)) — Studio відкриватиметься у вікні Edge, як раніше" }

# ---------------------------------------------------------------- 5. Claude Code
Step 'Claude Code'
$Claude = Join-Path $env:USERPROFILE '.local\bin\claude.exe'
if ((Get-Command claude -ErrorAction SilentlyContinue) -or (Test-Path $Claude)) { Ok 'вже є' }
elseif (Ask 'Claude Code не знайдено. Встановити з claude.ai (офіційний встановлювач)?') {
    powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://claude.ai/install.ps1 | iex' | Out-Host
    if (Test-Path $Claude) { Ok 'встановлено; під час першого запуску увійдіть у свій обліковий запис' } else { Warn 'не встановилося — https://claude.ai/install.ps1' }
} else { Warn 'без нього працюють лише редактор і перевірки: irm https://claude.ai/install.ps1 | iex' }

# ---------------------------------------------------------------- 6. локальна модель (необов'язково)
if ($LocalModel) {
    Step 'Локальна модель для перекладу без токенів Claude'
    & $Py -I (Join-Path $Skill 'scripts\ollama_setup.py') install
    if ($LASTEXITCODE -ne 0) { Warn 'не встановлено — решті це не заважає; можна повторити в Studio: «Огляд» → плитка «Переклад»' }
}

# ---------------------------------------------------------------- 7. перевірка
Step 'Перевірка'
& $Py -I (Join-Path $Root 'tools\check_env.py')
if ($LASTEXITCODE -ne 0) { Fail 'Перевірка не пройшла — див. рядки з XX.' }

Write-Host @"

Готово. Що далі:
  * ЇҐЄ Studio (проєкти, редактор рядків, прогрес, витрати):  studio\start_studio.bat
  * Новий українізатор: відкрийте Claude Code і напишіть, наприклад, «зроби українізатор для <назва гри>».
  * Якщо Claude Code уже був відкритий — перезапустіть його, щоб він побачив скіл.
"@
