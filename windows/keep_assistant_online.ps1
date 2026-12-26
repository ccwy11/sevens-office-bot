# Change only our paired assistant. Preserve the existing interactive logon trigger.
$ErrorActionPreference = 'Stop'
$service = New-Object -ComObject Schedule.Service
$service.Connect()
$folder = $service.GetFolder('\')
$name = 'Sevens-Assistant-Test'
$task = $folder.GetTask($name)
$definition = $task.Definition
$expected = Join-Path $PSScriptRoot 'test_assistant.bat'
if ($definition.Actions.Count -ne 1 -or $definition.Actions.Item(1).Path -ne $expected -or $definition.Principal.LogonType -ne 3) {
    throw 'Existing task does not match this installation.'
}
$backup = 'C:\CODE\3.sevens_backup\assistant_' + (Get-Date -Format yyyyMMdd_HHmmss) + '.xml'
[System.IO.File]::WriteAllText($backup, $task.Xml, [Text.Encoding]::Unicode)
$definition.Settings.ExecutionTimeLimit = 'PT0S'
$definition.Settings.RestartInterval = 'PT2M'
$definition.Settings.RestartCount = 5
$definition.Settings.MultipleInstances = 2
$definition.Settings.StartWhenAvailable = $true
$null = $folder.RegisterTaskDefinition($name, $definition, 4, $definition.Principal.UserId, $null, 3)
$checked = $folder.GetTask($name)
$checked.Definition.Settings | Select-Object ExecutionTimeLimit,RestartInterval,RestartCount,MultipleInstances
