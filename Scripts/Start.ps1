param([switch]$Demo,[switch]$Production)
$projectRoot=Split-Path -Parent $PSScriptRoot
$launcher=Join-Path $PSScriptRoot 'run_app.py'
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$arguments=@($launcher)
if($Demo){$arguments+='--demo'}
if($Production){$arguments+='--production'}
& $python @arguments
