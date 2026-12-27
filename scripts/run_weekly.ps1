$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$LogDir = Join-Path $ProjectRoot "logs"
$LogFile = Join-Path $LogDir "task_scheduler.log"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment Python not found: $PythonExe"
}

Push-Location $ProjectRoot

try {
    "[$(Get-Date -Format o)] Starting weekly pipeline" |
        Out-File -FilePath $LogFile -Append -Encoding utf8

    & $PythonExe -m app.automation.run_weekly *>> $LogFile
    $ExitCode = $LASTEXITCODE

    "[$(Get-Date -Format o)] Weekly pipeline exit code: $ExitCode" |
        Out-File -FilePath $LogFile -Append -Encoding utf8

    exit $ExitCode
}
finally {
    Pop-Location
}
