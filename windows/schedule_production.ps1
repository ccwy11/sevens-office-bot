# Run only during the coordinated handoff. Existing tasks must be inactive.
$ErrorActionPreference='Stop'
Set-Location "$PSScriptRoot\.."
& .\.venv\Scripts\python.exe -m operations.preflight --production
if ($LASTEXITCODE) { throw 'Production configuration incomplete' }
foreach ($name in @('keetapanda_auto','SalesBot-Daily','SalesBot-TestNight','SalesBot-Monthly','gmail sales importer','Sevens-Test-gmail','Sevens-Test-late','Sevens-Test-summary','Sevens-Assistant-Test')) {
    $task = schtasks.exe /query /TN $name /XML 2>$null
    if ($LASTEXITCODE -eq 0) {
        $xml = [xml]($task -join [Environment]::NewLine)
        if ($xml.Task.Settings.Enabled -ne 'false') {throw "Review overlapping task $name before switching"}
    }
}
function Register-OfficeJob($Name,$Action,$Trigger) {
    $limit = switch ($Name) {
        'Intake' { [TimeSpan]::Zero }
        'sales' { [TimeSpan]::FromMinutes(165) }
        'settlement' { [TimeSpan]::FromMinutes(60) }
        default { [TimeSpan]::FromMinutes(15) }
    }
    $settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit $limit -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName "Sevens-$Name" -Action $Action -Trigger $Trigger -Settings $settings -User $env:USERNAME
}
Register-OfficeJob 'Intake' (New-ScheduledTaskAction -Execute "$PSScriptRoot\start_intake.bat") (New-ScheduledTaskTrigger -AtLogOn)
foreach ($job in @(@('sales','21:00'),@('gmail','22:00'),@('summary','22:15'),@('late','22:45'),@('settlement','09:15'))) {
    Register-OfficeJob $job[0] (New-ScheduledTaskAction -Execute "$PSScriptRoot\nightly.bat" -Argument $job[0]) (New-ScheduledTaskTrigger -Daily -At $job[1])
}
