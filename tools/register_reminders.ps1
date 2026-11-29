param(
    [Parameter(Mandatory = $true)][string]$RunDirectory,
    [string]$PythonExe = (Get-Command python -ErrorAction Stop).Source,
    [ValidatePattern('^([01][0-9]|2[0-3]):[0-5][0-9]$')][string]$At = '09:00',
    [string]$TaskName = 'EduRenew-DailyReminders'
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
$RunDirectory = (Resolve-Path -LiteralPath $RunDirectory).Path
if (-not (Test-Path -LiteralPath (Join-Path $RunDirectory 'messages.json'))) {
    throw 'messages.json is missing. Generate an approved run first.'
}
if ((Get-TimeZone).Id -ne 'Korea Standard Time') {
    throw 'Windows time zone must be Korea Standard Time for a 09:00 KST trigger.'
}
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    throw 'Task already exists. Review it before removing or changing it.'
}
$launcher = Join-Path $PSScriptRoot 'run_reminders.ps1'
$powerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}" -PythonExe "{1}" -RunDirectory "{2}"' -f $launcher, $PythonExe, $RunDirectory
$action = New-ScheduledTaskAction -Execute $powerShell -Argument $arguments -WorkingDirectory $repoRoot
$trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::ParseExact($At, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture))
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'EduRenew approved reminders; actual KST date; offline LLM; local SMTP.' | Out-Null
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State
