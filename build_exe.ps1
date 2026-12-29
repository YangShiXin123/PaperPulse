param(
    [ValidateSet("onefile", "onedir")]
    [string]$Mode = "onefile"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$VenvPip = Join-Path $ProjectRoot ".venv\Scripts\pip.exe"

if (-not (Test-Path $VenvPy)) {
    throw "Virtual environment not found: $VenvPy"
}

Write-Host "[1/4] Checking PyInstaller..." -ForegroundColor Cyan
$hasPyInstaller = $true
try {
    & $VenvPy -c "import PyInstaller" 2>$null
    if ($LASTEXITCODE -ne 0) { $hasPyInstaller = $false }
} catch {
    $hasPyInstaller = $false
}
if (-not $hasPyInstaller) {
    & $VenvPip install pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "Failed to install PyInstaller" }
}

Write-Host "[2/4] Checking application icon..." -ForegroundColor Cyan
$IconPath = Join-Path $ProjectRoot "paper_pulse\data\paper_pulse.ico"
$IconPngPath = Join-Path $ProjectRoot "paper_pulse\data\paper_pulse.png"
if (-not (Test-Path $IconPath)) {
    & $VenvPy (Join-Path $ProjectRoot "scripts\generate_icon.py")
    if ($LASTEXITCODE -ne 0) { throw "Failed to generate app icon" }
}

Write-Host "[3/4] Building PaperPulse ($Mode, windowed)..." -ForegroundColor Cyan
Push-Location $ProjectRoot
try {
    $extraArgs = @(
        "--collect-data", "certifi"
    )
    if (Test-Path $IconPath) {
        $extraArgs += @("--icon", $IconPath)
        $extraArgs += @("--add-data", "$IconPath;paper_pulse\data")
    }
    if (Test-Path $IconPngPath) {
        $extraArgs += @("--add-data", "$IconPngPath;paper_pulse\data")
    }
    $journalDb = Join-Path $ProjectRoot "paper_pulse\data\journal_metrics.db"
    if (Test-Path $journalDb) {
        $extraArgs += @("--add-data", "$journalDb;paper_pulse\data")
    }
    if ($Mode -eq "onefile") {
        $extraArgs += "--onefile"
    } else {
        $extraArgs += "--onedir"
    }

    $excludes = @(
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtWebChannel",
        "PySide6.QtWebSockets",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DExtras",
        "PySide6.Qt3DAnimation",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtQuick3D",
        "PySide6.QtQuickControls2",
        "PySide6.QtQml",
        "PySide6.QtCharts",
        "PySide6.QtGraphs",
        "PySide6.QtGraphsWidgets",
        "PySide6.QtDesigner",
        "PySide6.QtUiTools",
        "PySide6.QtSql",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtBluetooth",
        "PySide6.QtPositioning",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtSerialBus",
        "PySide6.QtTest",
        "PySide6.QtVirtualKeyboard",
        "PySide6.QtNfc",
        "PySide6.QtSpatialAudio",
        "PySide6.QtHttpServer",
        "PySide6.QtGrpc",
        "PySide6.QtProtobuf",
        "PySide6.QtRemoteObjects",
        "PySide6.QtScxml",
        "PySide6.QtStateMachine",
        "PySide6.QtSvg",
        "PySide6.QtSvgWidgets",
        "PySide6.QtPrintSupport",
        "PySide6.QtConcurrent",
        "PySide6.QtDBus",
        "PySide6.QtHelp",
        "pytest",
        "pygments",
        "tkinter"
    )
    foreach ($mod in $excludes) {
        $extraArgs += @("--exclude-module", $mod)
    }

    & $VenvPy -m PyInstaller `
        --noconfirm `
        --clean `
        --windowed `
        --name PaperPulse `
        @extraArgs `
        run_widget.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

    Write-Host "[4/4] Packaging shareable zip archive..." -ForegroundColor Cyan
    $ReleaseStage = Join-Path $ProjectRoot "dist\release_stage"
    if (Test-Path $ReleaseStage) { Remove-Item -Recurse -Force $ReleaseStage }
    New-Item -ItemType Directory -Path $ReleaseStage | Out-Null

    if ($Mode -eq "onefile") {
        Copy-Item (Join-Path $ProjectRoot "dist\PaperPulse.exe") (Join-Path $ReleaseStage "PaperPulse.exe")
        $ZipName = "PaperPulse-Win64-Portable.zip"
    } else {
        Copy-Item -Recurse (Join-Path $ProjectRoot "dist\PaperPulse") (Join-Path $ReleaseStage "PaperPulse")
        $ZipName = "PaperPulse-Win64-Folder.zip"
    }

    $GuideSrc = Get-ChildItem (Join-Path $ProjectRoot "docs\*.txt") | Select-Object -First 1
    if ($null -ne $GuideSrc) {
        $GuideDstDir = if ($Mode -eq "onefile") { $ReleaseStage } else { Join-Path $ReleaseStage "PaperPulse" }
        Copy-Item $GuideSrc.FullName (Join-Path $GuideDstDir $GuideSrc.Name)
    }

    $ZipPath = Join-Path $ProjectRoot "dist\$ZipName"
    if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
    if ($Mode -eq "onefile") {
        Compress-Archive -Path (Join-Path $ReleaseStage "*") -DestinationPath $ZipPath -Force
    } else {
        Compress-Archive -Path (Join-Path $ReleaseStage "PaperPulse") -DestinationPath $ZipPath -Force
    }
    Remove-Item -Recurse -Force $ReleaseStage

    $zipSizeMB = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
    Write-Host "Build succeeded!" -ForegroundColor Green
    if ($Mode -eq "onefile") {
        $exeSizeMB = [math]::Round((Get-Item (Join-Path $ProjectRoot "dist\PaperPulse.exe")).Length / 1MB, 1)
        Write-Host "  Standalone exe: $(Join-Path $ProjectRoot 'dist\PaperPulse.exe') ($exeSizeMB MB)" -ForegroundColor Green
    }
    Write-Host "  Shareable zip : $ZipPath ($zipSizeMB MB)" -ForegroundColor Green
}
finally {
    Pop-Location
}
