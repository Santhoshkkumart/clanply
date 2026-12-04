$ErrorActionPreference = 'Stop'
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    throw 'Run setup.ps1 first to create the project Python environment.'
}
Push-Location $PSScriptRoot
try {
    & $projectPython -m ui.overlay
    if ($LASTEXITCODE -ne 0) { throw 'ClanPly could not start. Run .venv\Scripts\python.exe -m doctor --gui for details.' }
} finally {
    Pop-Location
}
