# Збирає вікно ЇҐЄ Studio (studio\shell\bin\StudioShell.exe): та сама сторінка у WebView2, акрил Windows 11,
# прогрес на іконці в панелі завдань. Потрібне лише те, що вже є в Windows: компілятор C# з .NET Framework 4
# і середовище WebView2 (частина Edge). WebView2 SDK завантажується один раз з NuGet (закріплена версія + SHA-256).
# Викликає setup.ps1; повторний запуск безпечний (перезбирає, лише коли StudioShell.cs новіший за exe).
$ErrorActionPreference = 'Stop'
$Here = $PSScriptRoot; $Bin = Join-Path $Here 'bin'; $Exe = Join-Path $Bin 'StudioShell.exe'
$Csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$WvVersion = '1.0.4370.26'; $WvSha256 = '1C0DACAC84B70109B3FD42F90C53A0BA942ABC3A87590D7A4E0CCD86E4A06CF4'
if (-not (Test-Path $Csc)) { throw 'немає компілятора C# (.NET Framework 4)' }
New-Item -ItemType Directory -Force $Bin | Out-Null
$Core = Join-Path $Bin 'Microsoft.Web.WebView2.Core.dll'; $Forms = Join-Path $Bin 'Microsoft.Web.WebView2.WinForms.dll'
if (-not (Test-Path $Core)) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $pkg = Join-Path $env:TEMP "webview2.$WvVersion.zip"; $x = Join-Path $env:TEMP "webview2.$WvVersion"
    Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$WvVersion/microsoft.web.webview2.$WvVersion.nupkg" -OutFile $pkg -UseBasicParsing
    if ((Get-FileHash $pkg -Algorithm SHA256).Hash -ne $WvSha256) { Remove-Item $pkg; throw 'пакет WebView2 SDK не той (SHA-256 не збігається)' }
    Expand-Archive $pkg $x -Force
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'win-arm64' } else { 'win-x64' }
    Copy-Item "$x\lib\net462\Microsoft.Web.WebView2.Core.dll", "$x\lib\net462\Microsoft.Web.WebView2.WinForms.dll", "$x\runtimes\$arch\native\WebView2Loader.dll" $Bin
    Remove-Item $pkg, $x -Recurse -Force
}
$Src = Join-Path $Here 'StudioShell.cs'
if ((Test-Path $Exe) -and (Get-Item $Exe).LastWriteTime -ge (Get-Item $Src).LastWriteTime) { return 'вже зібрано' }
# A running Studio window keeps its exe locked, but a running exe may be renamed: it keeps working, the new one starts next time
Get-ChildItem $Bin -Filter 'StudioShell.exe.*.old' | Remove-Item -ErrorAction SilentlyContinue
if (Test-Path $Exe) { Move-Item $Exe "$Exe.$(Get-Date -Format yyyyMMddHHmmss).old" }
& $Csc /nologo /codepage:65001 /target:winexe /optimize+ "/out:$Exe" "/win32icon:$Here\studio.ico" "/win32manifest:$Here\app.manifest" `
    /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$Core" "/r:$Forms" $Src | Where-Object { $_ -match 'error' } | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0) { throw 'компіляція StudioShell.cs не вдалася' }
'зібрано'
