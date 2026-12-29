$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$cfgTemplate = Join-Path $scriptDir 'gamestate_integration_douyin.cfg'
$configPath = Join-Path $scriptDir 'config.json'

$port = 35577
if (Test-Path -LiteralPath $configPath) {
    try {
        $cfg = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
        if ($cfg.port) {
            $port = [int]$cfg.port
        }
    } catch {
        Write-Host 'Could not read config.json; using default port 35577.'
    }
}

function Find-CS2CfgDirectory {
    $libraryRoots = New-Object System.Collections.Generic.List[string]

    $steamPath = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    if ($steamPath) {
        $libraryRoots.Add($steamPath)
        $vdf = Join-Path $steamPath 'steamapps\libraryfolders.vdf'
        if (Test-Path -LiteralPath $vdf) {
            $text = Get-Content -LiteralPath $vdf -Raw
            foreach ($m in [regex]::Matches($text, '"path"\s+"([^"]+)"')) {
                $p = [regex]::Unescape($m.Groups[1].Value)
                if ($p -and (Test-Path -LiteralPath $p)) {
                    $libraryRoots.Add($p)
                }
            }
        }
    }

    foreach ($root in ($libraryRoots | Select-Object -Unique)) {
        $candidate = Join-Path $root 'steamapps\common\Counter-Strike Global Offensive\game\csgo\cfg'
        if (Test-Path -LiteralPath $candidate) {
            return $candidate
        }
    }
    return $null
}

$cfgDir = Find-CS2CfgDirectory
if (-not $cfgDir) {
    Write-Host 'Could not find the CS2 game\csgo\cfg folder automatically.'
    Write-Host 'Please copy gamestate_integration_douyin.cfg into game\csgo\cfg manually.'
    exit 1
}

$template = Get-Content -LiteralPath $cfgTemplate -Raw
$template = [regex]::Replace($template, 'http://127\.0\.0\.1:\d+', ("http://127.0.0.1:{0}" -f $port))

$destination = Join-Path $cfgDir 'gamestate_integration_douyin.cfg'
[IO.File]::WriteAllText($destination, $template, (New-Object System.Text.UTF8Encoding($false)))

Write-Host ('Generated GSI config for port {0} and copied it to:' -f $port)
Write-Host ('  ' + $destination)
Write-Host ''
Write-Host 'Done. Fully quit CS2, restart it, then run cs-douyin.exe (or start.bat).'
