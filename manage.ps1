$ErrorActionPreference = 'SilentlyContinue'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$lockPath = Join-Path $scriptDir 'plugin.lock'
$configPath = Join-Path $scriptDir 'config.json'

$port = 35577
if (Test-Path -LiteralPath $configPath) {
    try {
        $cfg = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
        if ($cfg.port) {
            $port = [int]$cfg.port
        }
    } catch {
        $port = 35577
    }
}

$lockPid = $null
if (Test-Path -LiteralPath $lockPath) {
    try {
        $lock = Get-Content -LiteralPath $lockPath -Raw | ConvertFrom-Json
        if ($lock.pid) {
            $lockPid = [int]$lock.pid
        }
    } catch {
        $lockPid = $null
    }
}

$lines = netstat -ano | Select-String (':{0}\s' -f $port) | Select-String 'LISTENING'
if (-not $lines) {
    Write-Host "No plugin listener is running on port $port."
    if (Test-Path -LiteralPath $lockPath) {
        Write-Host '(A lock file exists, but no listener is actually running.)'
    }
    exit 0
}

$pids = @($lines | ForEach-Object { ($_.Line.Trim() -split '\s+')[-1] } | Sort-Object -Unique)

if ($lockPid) {
    Write-Host "Current instance (from plugin.lock): PID $lockPid"
} else {
    Write-Host 'No lock file; cannot tell which listener is current.'
}

Write-Host "Listeners on port $port :"
foreach ($procId in $pids) {
    $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
    $name = 'unknown'
    $start = 'unknown'
    if ($proc) {
        $name = $proc.ProcessName
        $start = $proc.StartTime
    }

    $cmd = ''
    try {
        $wmi = Get-CimInstance Win32_Process -Filter "ProcessId=$procId" -ErrorAction Stop
        $cmd = $wmi.CommandLine
    } catch {
        $cmd = '(command line unavailable)'
    }
    if ($cmd -and $cmd.Length -gt 120) {
        $cmd = $cmd.Substring(0, 120) + '...'
    }

    $tag = ' [STALE - safe to kill]'
    if ($lockPid -and [int]$procId -eq $lockPid) {
        $tag = ' [CURRENT - keep]'
    }

    Write-Host ("  PID {0}  ({1})  started {2}{3}" -f $procId, $name, $start, $tag)
    if ($cmd) {
        Write-Host ("    command: {0}" -f $cmd)
    }
}

$answer = Read-Host 'Kill only the STALE listeners? (y/n)'
if ($answer -eq 'y' -or $answer -eq 'Y') {
    foreach ($procId in $pids) {
        if ($lockPid -and [int]$procId -eq $lockPid) {
            continue
        }
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        Write-Host ("Killed PID {0}" -f $procId)
    }
    Write-Host 'Done.'
} else {
    Write-Host 'No changes made.'
}
