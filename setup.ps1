# Українізатор — встановлення на цьому комп'ютері.
# Запуск: подвійний клік по setup.bat (або: powershell -ExecutionPolicy Bypass -File setup.ps1)
# Що робить:
#   1) створює середовище Python venv_uk і ставить пакети з requirements.txt;
#   2) підключає скіл до Claude Code: %USERPROFILE%\.claude\skills\ukrainizer -> посилання на теку skill\ цього репо
#      (стара окрема копія скіла, якщо була, переноситься в %USERPROFILE%\.claude\ukrainizer-skill-backup-<дата>);
#   3) перевіряє все разом (tools\check_env.py).
# Повторний запуск безпечний: лише доставляє те, чого бракує.
param([switch]$NoSkillLink)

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

Write-Host "Українізатор: встановлення в $Root"
if ($Root -ne 'D:\UKRAINIZER') {
    Warn "Інструкції скіла посилаються на D:\UKRAINIZER (venv_uk, словники, проєкти). Найкраще, щоб репо лежало саме там."
}

# ---------------------------------------------------------------- 1. Python + venv_uk
Step 'Python і середовище venv_uk'
if (-not (Test-Path $Py)) {
    $base = $null
    foreach ($cand in @(@('py', '-3'), @('python'))) {
        if (-not (Get-Command $cand[0] -ErrorAction SilentlyContinue)) { continue }
        $exe = $cand[0]; $rest = @($cand | Select-Object -Skip 1)
        $ver = $null
        try { $ver = & $exe @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null } catch { }
        if ($LASTEXITCODE -eq 0 -and $ver) {
            if ([version]$ver -ge [version]'3.11') { $base = $cand; break }
            Warn "Знайдено Python $ver — застарий, потрібен 3.11 або новіший."
        }
    }
    if (-not $base) {
        Fail "Python 3.11+ не знайдено. Встановіть з https://www.python.org/downloads/ (позначте «Add python.exe to PATH») і запустіть setup.bat ще раз."
    }
    $exe = $base[0]; $rest = @($base | Select-Object -Skip 1)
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

# ---------------------------------------------------------------- 3. перевірка
Step 'Перевірка'
& $Py -I (Join-Path $Root 'tools\check_env.py')
if ($LASTEXITCODE -ne 0) { Fail 'Перевірка не пройшла — див. рядки з XX.' }

Write-Host @"

Готово. Що далі:
  * Studio (огляд проєктів, прогрес, витрати):  studio\start_studio.bat
  * Новий українізатор: відкрийте Claude Code і напишіть, наприклад, «зроби українізатор для <назва гри>».
  * Якщо Claude Code уже був відкритий — перезапустіть його, щоб він побачив скіл.
"@
