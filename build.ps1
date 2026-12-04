param(
    [string]$Python = '',
    [switch]$SkipInstall
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not $Python) {
    $Python = Join-Path $PSScriptRoot '.venv-py313/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $Python)) {
        & (Join-Path $PSScriptRoot 'setup.ps1')
        if (-not (Test-Path -LiteralPath $Python)) { throw 'Setup failed to create the Python environment.' }
    }
}
& $Python -E -s check_environment.py
if ($LASTEXITCODE -ne 0) { throw 'Environment verification failed. Run setup.bat.' }
if (-not $SkipInstall) {
    & $Python -E -s -m pip install --only-binary=:all: -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Build tool installation failed.' }
}
$buildArguments = @('-E', '-s', 'build_bundle.py')
& $Python @buildArguments
if ($LASTEXITCODE -ne 0) { throw 'Build failed. See the output above.' }
Write-Host 'Build complete. See dist/build-report.json for actual sizes.'
