param(
    [string] $Python = 'python',
    [string] $ReleaseDirectory = (Join-Path $PSScriptRoot '发布'),
    [string] $BuildDirectory = (Join-Path ([System.IO.Path]::GetTempPath()) ('VehicleTaxDesk-build-' + $PID))
)

$ErrorActionPreference = 'Stop'
$workspace = $PSScriptRoot
$release = [System.IO.Path]::GetFullPath($ReleaseDirectory)
$buildTemp = [System.IO.Path]::GetFullPath($BuildDirectory)
New-Item -ItemType Directory -Force -Path $release, $buildTemp | Out-Null
$env:PYINSTALLER_CONFIG_DIR = Join-Path $buildTemp 'cache'
$target = Join-Path $release '汽车消费税计算助手/汽车消费税计算助手.exe'
$active = Get-Process -Name '汽车消费税计算助手' -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -eq $target }
if ($active) {
    throw '此发布目录的程序正在运行。请通过 -ReleaseDirectory 指定新版的发布目录。'
}

$buildArgs = @(
    '-m', 'PyInstaller', '--noconfirm', '--onedir', '--windowed',
    '--name', '汽车消费税计算助手', '--icon', (Join-Path $workspace 'taxdesk/vehicle.ico'), '--distpath', $release,
    '--workpath', (Join-Path $buildTemp 'work'), '--specpath', $buildTemp,
    '--paths', $workspace, (Join-Path $workspace 'app.py')
)
& $Python @buildArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller 打包失败，退出码 $LASTEXITCODE"
}

# Qt expects the ICU interface from Windows. A third-party ICU on PATH can
# otherwise be collected under the same DLL name and shadow the system copy.
$runtime = Join-Path $release '汽车消费税计算助手/_internal'
foreach ($name in @('icuuc.dll', 'icudt73.dll')) {
    $dll = Join-Path $runtime $name
    if (Test-Path -LiteralPath $dll -PathType Leaf) {
        Remove-Item -LiteralPath $dll
    }
}
