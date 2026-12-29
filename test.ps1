$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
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

$uri = "http://127.0.0.1:$port/"

try {
    Invoke-WebRequest -UseBasicParsing -Uri $uri -Method Post -ContentType 'application/json' -Body '{"provider":{"steamid":"TEST"},"player":{"steamid":"TEST","activity":"playing","state":{"health":100}}}' | Out-Null
    Start-Sleep -Milliseconds 300
    Invoke-WebRequest -UseBasicParsing -Uri $uri -Method Post -ContentType 'application/json' -Body '{"provider":{"steamid":"TEST"},"player":{"steamid":"TEST","activity":"playing","state":{"health":0}}}' | Out-Null
    Write-Host 'Sent alive + death test payloads.'
    Write-Host 'If start.bat is running, the plugin should now open or focus Douyin.'
} catch {
    Write-Host "Test failed: $($_.Exception.Message)"
    Write-Host 'Make sure start.bat is running first.'
}
