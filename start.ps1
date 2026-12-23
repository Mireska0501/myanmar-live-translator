# Windows launcher for Myanmar Live Translator (port).
#   .\start.ps1                    -> Gradio GUI (http://127.0.0.1:7860)
#   .\start.ps1 --direction my2en  -> CLI run with those args
#   .\start.ps1 --list-devices     -> CLI device list
#   .\start.ps1 --setup            -> create parent venv + install packages
# Works from any directory: paths are resolved relative to this script.
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Args)

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Parent = Split-Path -Parent $Root
$Venv = Join-Path $Parent ".venv"
$Py = Join-Path $Venv "Scripts\python.exe"

if ($Args -contains "--setup") {
    $launcher = "py"
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { $launcher = "python" }
    if (-not (Get-Command $launcher -ErrorAction SilentlyContinue)) {
        Write-Error "Python not found. Install Python 3.11+ from python.org (tick 'Add python.exe to PATH')."
        exit 1
    }
    if (-not (Test-Path $Py)) {
        if ($launcher -eq "py") {
            & py -3.12 -m venv $Venv
            if ($LASTEXITCODE -ne 0) { & py -3 -m venv $Venv }
        } else {
            & python -m venv $Venv
        }
    }
    & $Py -m pip install --upgrade pip
    & $Py -m pip install -e "$Root[windows]"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Setup failed during pip install. See the error above and retry."
        exit 1
    }
    Write-Host "Setup done. Model weights are NOT downloaded; see WINDOWS.md."
    exit 0
}

if (-not (Test-Path $Py)) {
    Write-Error "Python venv not found: $Py — run: .\start.ps1 --setup"
    exit 1
}
$env:PYTHONPATH = Join-Path $Root "src"
$env:HF_HOME = Join-Path $Parent ".cache\huggingface"
if ($Args.Count -eq 0) {
    & $Py -m myanmar_live_translator --gui
} else {
    & $Py -m myanmar_live_translator @Args
}
exit $LASTEXITCODE
