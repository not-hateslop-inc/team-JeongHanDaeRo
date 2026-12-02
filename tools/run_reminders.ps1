param(
    [Parameter(Mandatory = $true)][string]$PythonExe,
    [Parameter(Mandatory = $true)][string]$RunDirectory,
    [switch]$Preview
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$logDirectory = Join-Path $repoRoot '.cache\reminders\logs'
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
$logFile = Join-Path $logDirectory ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N') + '.log')
$exitCode = 1
$oldMode = $env:EDURENEW_LLM
$oldEncoding = $env:PYTHONIOENCODING
$oldConsoleEncoding = [Console]::OutputEncoding
$oldOutputEncoding = $OutputEncoding
Push-Location $repoRoot
try {
    $env:EDURENEW_LLM = 'offline'
    $env:PYTHONIOENCODING = 'utf-8'
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $OutputEncoding = [Console]::OutputEncoding
    $cliArgs = @('-X', 'utf8', '-m', 'edurenew', 'remind', '--run', $RunDirectory)
    if (-not $Preview) { $cliArgs += '--send' }
    # No --today: the CLI uses the actual date in Asia/Seoul.
    # Windows PowerShell 5 turns native stderr into a terminating error under
    # Stop, hiding the CLI's sanitized reason and exit code. Capture streams
    # as files instead; the CLI already removes SMTP server response details.
    $stderrFile = $logFile + '.stderr'
    $quotedArgs = $cliArgs | ForEach-Object { '"' + $_ + '"' }
    $process = Start-Process -FilePath $PythonExe -ArgumentList $quotedArgs -WorkingDirectory $repoRoot -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $logFile -RedirectStandardError $stderrFile
    $exitCode = $process.ExitCode
    if (Test-Path -LiteralPath $stderrFile) {
        Get-Content -LiteralPath $stderrFile -Encoding utf8 | Add-Content -LiteralPath $logFile -Encoding utf8
        Remove-Item -LiteralPath $stderrFile
    }
    Add-Content -LiteralPath $logFile -Value "Reminder CLI exit code: $exitCode" -Encoding utf8
}
catch {
    # Do not log exception text that could contain credentials.
    Add-Content -LiteralPath $logFile -Value 'Reminder launcher failed. Check Python path and local configuration.'
}
finally {
    $env:EDURENEW_LLM = $oldMode
    $env:PYTHONIOENCODING = $oldEncoding
    [Console]::OutputEncoding = $oldConsoleEncoding
    $OutputEncoding = $oldOutputEncoding
    Pop-Location
}
Write-Output "Reminder exit code: $exitCode; log: $logFile"
exit $exitCode
