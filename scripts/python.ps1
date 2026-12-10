# Use the venv's original interpreter when Windows Application Control blocks its copied executable.
$projectRoot = Split-Path -Parent $PSScriptRoot
$config = Join-Path $projectRoot '.venv/pyvenv.cfg'
if (-not (Test-Path -LiteralPath $config)) { throw 'Create .venv and install requirements first. See README.md.' }
$homeLine = Get-Content -LiteralPath $config | Where-Object { $_ -match '^home\s*=' } | Select-Object -First 1
$baseDir = ($homeLine -split '=',2)[1].Trim()
$pythonPath = Join-Path $baseDir 'python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { $pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe' }
$previousPath = $env:PYTHONPATH
$env:PYTHONPATH = Join-Path $PSScriptRoot 'runtime'
$env:PYTHONIOENCODING = 'utf-8'
Push-Location $projectRoot
try { & $pythonPath @args; $code = $LASTEXITCODE }
finally { Pop-Location; $env:PYTHONPATH = $previousPath }
exit $code
