$ErrorActionPreference = 'Stop'
$jobs = @{gmail='22:00';summary='22:15';late='22:45'}
foreach ($job in $jobs.Keys) {
    $name="Sevens-Test-$job"
    $action="$PSScriptRoot\nightly.bat $job"
    schtasks.exe /create /TN $name /SC DAILY /ST $jobs[$job] /IT /TR $action
    if ($LASTEXITCODE -ne 0) {throw "Check existing task $name"}
    schtasks.exe /query /TN $name /FO CSV /NH
}
