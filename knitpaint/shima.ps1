param(
    [Parameter(Position=0, Mandatory=$true)]
    [string]$Action,
    [Parameter(Position=1, ValueFromRemainingArguments=$true)]
    [string[]]$Arguments
)
$ErrorActionPreference = 'Stop'
$shimaPython = $env:SHIMA_PYTHON
$shimaPythonArguments = @()
if (-not $shimaPython) {
    $shimaLocalPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $shimaLocalPython) {
        $shimaPython = $shimaLocalPython
    } else {
        $shimaPythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($shimaPythonCommand -and $shimaPythonCommand.Source -notlike '*\WindowsApps\*') {
            $shimaPython = $shimaPythonCommand.Source
        } else {
            $shimaPyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
            if ($shimaPyLauncher) {
                $shimaPython = $shimaPyLauncher.Source
                $shimaPythonArguments = @('-3')
            }
        }
    }
}
if (-not $shimaPython -or -not (Test-Path -LiteralPath $shimaPython)) {
    throw 'Create .venv and install this module, or set SHIMA_PYTHON to the Python executable.'
}
& $shimaPython @shimaPythonArguments (Join-Path $PSScriptRoot 'shima_cli.py') $Action @Arguments
exit $LASTEXITCODE
