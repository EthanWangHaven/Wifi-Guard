param(
    [string]$Python = "",
    [string]$Iscc = "",
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location -LiteralPath $Root

function Assert-InProject([string]$Target) {
    $rootFull = [IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $targetFull = [IO.Path]::GetFullPath($Target)
    if (-not $targetFull.StartsWith($rootFull, [StringComparison]::OrdinalIgnoreCase)) {
        throw "拒绝操作项目目录外的路径: $targetFull"
    }
}

function Clear-BuildDirectory([string]$Target) {
    Assert-InProject $Target
    if ([IO.Directory]::Exists($Target)) { [IO.Directory]::Delete($Target, $true) }
}

if (-not $Python) {
    $venvPython = Join-Path $Root ".venv-build\Scripts\python.exe"
    if (Test-Path -LiteralPath $venvPython) {
        $Python = $venvPython
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        $Python = (Get-Command py).Source
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        $Python = (Get-Command python).Source
    } else {
        throw "找不到 Python。请传入 -Python 指定 python.exe。"
    }
}

& $Python -m PyInstaller --version | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "未安装 PyInstaller。请先执行: & '$Python' -m pip install -r packaging\requirements-build.txt"
}

$distDir = Join-Path $Root "dist"
$stagingDir = Join-Path $distDir "staging"
$buildDir = Join-Path $Root "build"

Clear-BuildDirectory $stagingDir
Clear-BuildDirectory $buildDir
[IO.Directory]::CreateDirectory($stagingDir) | Out-Null
[IO.Directory]::CreateDirectory((Join-Path $buildDir "spec")) | Out-Null
[IO.Directory]::CreateDirectory((Join-Path $buildDir "pyinstaller")) | Out-Null

$iconPath = Join-Path $Root "assets\wifi_guard.ico"
$versionFile = Join-Path $Root "packaging\version_info.txt"
$entryScript = Join-Path $Root "src\wifi_guard_launcher.py"

$pyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm", "--clean", "--onefile", "--windowed",
    "--name", "WifiGuard",
    "--icon", $iconPath,
    "--paths", (Join-Path $Root "src"),
    "--add-data", ((Join-Path $Root "assets") + ";assets"),
    "--add-data", ((Join-Path $Root "docs") + ";docs"),
    "--version-file", $versionFile,
    "--distpath", $stagingDir,
    "--workpath", (Join-Path $buildDir "pyinstaller"),
    "--specpath", (Join-Path $buildDir "spec"),
    $entryScript
)

& $Python @pyInstallerArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }

$exePath = Join-Path $stagingDir "WifiGuard.exe"
if (-not (Test-Path -LiteralPath $exePath)) { throw "未生成 $exePath" }

[IO.Directory]::CreateDirectory((Join-Path $stagingDir "assets")) | Out-Null
[IO.Directory]::CreateDirectory((Join-Path $stagingDir "docs")) | Out-Null
Copy-Item -LiteralPath $iconPath -Destination (Join-Path $stagingDir "assets\wifi_guard.ico") -Force
$helpFile = Get-ChildItem -LiteralPath (Join-Path $Root "docs") -Filter "*.md" | Select-Object -First 1
if ($helpFile) {
    Copy-Item -LiteralPath $helpFile.FullName -Destination (Join-Path $stagingDir "docs\使用说明.md") -Force
}
Copy-Item -LiteralPath (Join-Path $Root "README.md") -Destination (Join-Path $stagingDir "README.md") -Force

Write-Host "已生成: $exePath"

if ($SkipInstaller) { exit 0 }

if (-not $Iscc) {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    )
    $Iscc = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (-not $Iscc) {
    $cmd = Get-Command iscc -ErrorAction SilentlyContinue
    if ($cmd) { $Iscc = $cmd.Source }
}
if (-not $Iscc) {
    throw "找不到 Inno Setup 的 ISCC.exe。请安装 Inno Setup 6，或用 -Iscc 指定路径。"
}

& $Iscc (Join-Path $Root "packaging\wifi_guard.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup 编译安装包失败" }

$setupPath = Join-Path $distDir "WifiGuard-Setup-2.0.0.exe"
if (-not (Test-Path -LiteralPath $setupPath)) { throw "未生成安装包: $setupPath" }
$hash = (Get-FileHash -LiteralPath $setupPath -Algorithm SHA256).Hash
Write-Host "安装包已生成: $setupPath"
Write-Host "SHA256: $hash"
