param(
    [string]$Python = '',
    [string]$IndexUrl = 'https://pypi.org/simple'
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not $Python) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) {
        try {
            $resolvedPython = & $launcher.Source -3.13 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0) { $Python = ($resolvedPython | Select-Object -Last 1).Trim() }
        } catch { $Python = "" }
    }
    if (-not $Python) {
        $candidate = Join-Path $env:LOCALAPPDATA 'Programs/Python/Python313/python.exe'
        if (Test-Path -LiteralPath $candidate) { $Python = $candidate }
    }
}
if (-not $Python) { throw 'Python 3.13 x64 was not found. Use setup.ps1 -Python "C:\path\python.exe".' }
& $Python -I -c "import sys,sysconfig; assert sys.version_info[:2]==(3,13) and sys.maxsize>2**32 and not sysconfig.get_config_var('Py_GIL_DISABLED'), 'Standard CPython 3.13 x64 is required'"
if ($LASTEXITCODE -ne 0) { throw 'Python version check failed.' }
$environmentDir = Join-Path $PSScriptRoot '.venv-py313'
if (-not (Test-Path -LiteralPath $environmentDir)) {
    & $Python -I -m venv $environmentDir
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated environment.' }
}
$environmentPython = Join-Path $environmentDir 'Scripts/python.exe'
& $environmentPython -I -c "import sys; assert sys.version_info[:2]==(3,13), 'Existing environment is not Python 3.13'"
if ($LASTEXITCODE -ne 0) { throw 'Use a Python 3.13 virtual environment.' }
& $environmentPython -I -m pip install --upgrade --only-binary=:all: --index-url $IndexUrl pip
if ($LASTEXITCODE -ne 0) { throw 'pip installation failed.' }
& $environmentPython -I -m pip install --upgrade --force-reinstall --no-cache-dir --only-binary=:all: --index-url $IndexUrl -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $environmentPython -E -s check_environment.py --gui
if ($LASTEXITCODE -ne 0) { throw 'Environment verification failed.' }
Write-Host 'Ready. Run start.bat. IDE interpreter: .venv-py313/Scripts/python.exe'
