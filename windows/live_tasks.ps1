# Windows PowerShell 5.1. Run Stage, inspect Status, then Activate.
param([ValidateSet('Stage','Status','Activate','Rollback')][string]$Mode='Status')
$ErrorActionPreference='Stop'
$live=Join-Path $env:LOCALAPPDATA 'SevensLive'
$python='C:\CODE\2.sevens_26v2\sevens-office-bot\.venv\Scripts\python.exe'
$service=New-Object -ComObject Schedule.Service
$service.Connect()
$folder=$service.GetFolder('\')
$prior=@('SalesBot-Daily','SalesBot-TestNight','SalesBot-Monthly','gmail sales importer','Sevens-Test-gmail','Sevens-Test-summary','Sevens-Test-late','Sevens-Assistant-Test')
$schedule=[ordered]@{intake='logon';sales='21:00';gmail='22:00';summary='22:15';late='22:45';settlement='09:15'}
$account=$folder.GetTask('Sevens-Assistant-Test').Definition.Principal.UserId
function Confirm-LiveTasks {
    foreach($job in $schedule.Keys) {
        $task=$folder.GetTask("Sevens-Live-$job")
        $d=$task.Definition
        $act=$d.Actions.Item(1)
        if ($d.Actions.Count -ne 1 -or $act.Path -ne $python -or $act.WorkingDirectory -ne $live -or
            $act.Arguments -ne "-X utf8 -m operations.live $job" -or $d.Principal.LogonType -ne 3) {
            throw "Wrong task definition $job"
        }
        $tr=$d.Triggers.Item(1)
        if ($job -eq 'intake') {
            if ($tr.Type -ne 9) {throw 'Wrong logon trigger'}
        } elseif ($tr.Type -ne 2 -or $tr.StartBoundary.Substring(11,5) -ne $schedule[$job]) {
            throw "Wrong time $job"
        }
        "$job $($schedule[$job]) enabled=$($task.Enabled) state=$($task.State) next=$($task.NextRunTime) restart=$($d.Settings.RestartCount)"
    }
}
function Restore-Previous {
    foreach ($job in $schedule.Keys) { $folder.GetTask("Sevens-Live-$job").Enabled=$false }
    if ($folder.GetTask('Sevens-Live-intake').State -eq 4) {
        Set-Content -Path "$live\intake\STOP" -Value stop
        Start-Sleep -Seconds 8
    }
    foreach ($job in $schedule.Keys) {
        if ($folder.GetTask("Sevens-Live-$job").State -in 2,4) { throw 'Wait for live jobs to finish before rollback' }
    }
    foreach ($name in $prior) { $folder.GetTask($name).Enabled=$true }
    $pilot=$folder.GetTask('Sevens-Assistant-Test')
    if ($pilot.State -eq 3) { $null=$pilot.Run($null) }
}
Set-Location $live
if ($Mode -in 'Stage','Activate') {
    & $python -X utf8 -m operations.live check
    if ($LASTEXITCODE) {throw 'Preflight failed'}
    if ($folder.GetTask('keetapanda_auto').Enabled) {throw 'Legacy collector active'}
    foreach($name in $prior) {
        $old=$folder.GetTask($name)
        if (!$old.Enabled -or ($name -ne 'Sevens-Assistant-Test' -and $old.State -ne 3)) { throw "Check old task $name" }
    }
}
if ($Mode -eq 'Stage') {
    if ($folder.GetTasks(1) | Where-Object Name -like 'Sevens-Live-*') {throw 'Already staged'}
    foreach ($job in $schedule.Keys) {
        $d=$service.NewTask(0)
        $d.Principal.UserId=$account
        $d.Principal.LogonType=3
        $d.Settings.Enabled=$false
        $d.Settings.MultipleInstances=2
        $d.Settings.DisallowStartIfOnBatteries=$false
        $d.Settings.StopIfGoingOnBatteries=$false
        $d.Settings.ExecutionTimeLimit='PT15M'
        if ($job -eq 'intake') {
            $d.Settings.ExecutionTimeLimit='PT0S'
            $d.Settings.RestartInterval='PT2M'
            $d.Settings.RestartCount=5
            $d.Settings.StartWhenAvailable=$true
            $tr=$d.Triggers.Create(9)
            $tr.UserId=$account
        } else {
            if ($job -eq 'sales') { $d.Settings.ExecutionTimeLimit='PT165M' }
            if ($job -eq 'settlement') { $d.Settings.ExecutionTimeLimit='PT60M' }
            $tr=$d.Triggers.Create(2)
            $tr.StartBoundary=(Get-Date -Format 'yyyy-MM-dd')+'T'+$schedule[$job]+':00'
            $tr.DaysInterval=1
        }
        $act=$d.Actions.Create(0)
        $act.Path=$python
        $act.Arguments="-X utf8 -m operations.live $job"
        $act.WorkingDirectory=$live
        $null=$folder.RegisterTaskDefinition("Sevens-Live-$job",$d,2,$account,$null,3)
    }
}
if ($Mode -eq 'Activate') {
    Confirm-LiveTasks
    if (Test-Path "$live\intake\STOP") {throw 'Intake stopped'}
    foreach ($job in $schedule.Keys) {
        if ($folder.GetTask("Sevens-Live-$job").Enabled) {throw 'Already active'}
    }
    $backup=Join-Path $env:LOCALAPPDATA ('SevensBeforeLive-'+(Get-Date -Format yyyyMMddHHmmss))
    New-Item -ItemType Directory -Path $backup | Out-Null
    foreach($name in $prior) {
        [IO.File]::WriteAllText("$backup\$name.xml",$folder.GetTask($name).Xml,[Text.Encoding]::Unicode)
    }
    try {
        foreach($name in $prior) { $folder.GetTask($name).Enabled=$false }
        $pilot=$folder.GetTask('Sevens-Assistant-Test')
        if ($pilot.GetInstances(0).Count) { $pilot.Stop(0) }
        Start-Sleep -Seconds 3
        foreach ($name in $prior) {
            $old=$folder.GetTask($name)
            if ($old.Enabled -or $old.GetInstances(0).Count) {throw "Still running $name"}
        }
        foreach($job in $schedule.Keys) { $folder.GetTask("Sevens-Live-$job").Enabled=$true }
        $null=$folder.GetTask('Sevens-Live-intake').Run($null)
        Start-Sleep -Seconds 12
        if ($folder.GetTask('Sevens-Live-intake').State -ne 4) { throw 'Intake failed' }
    } catch {
        Restore-Previous
        throw
    }
}
if ($Mode -eq 'Rollback') { Restore-Previous }
Confirm-LiveTasks
