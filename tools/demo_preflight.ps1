[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
$backendEnv = Join-Path $repository 'backend\.env'

function Get-DemoSetting([string]$Key) {
    $value = [Environment]::GetEnvironmentVariable($Key)
    if ($value) { return $value }
    if (Test-Path -LiteralPath $backendEnv -PathType Leaf) {
        $entry = Select-String -LiteralPath $backendEnv -Pattern ('^\s*' + [regex]::Escape($Key) + '\s*=') | Select-Object -Last 1
        if ($entry) { return ($entry.Line -split '=', 2)[1].Trim().Trim('"').Trim("'") }
    }
}

function Test-DemoCheck([string]$Name, [scriptblock]$Probe) {
    try {
        $detail = & $Probe
        Write-Host "PASS  $Name - $detail" -ForegroundColor Green
        return $true
    } catch {
        Write-Host "FAIL  $Name - $($_.Exception.Message)" -ForegroundColor Red
        return $false
    }
}

function Get-DemoRecognitionWorkers {
    Get-CimInstance Win32_Process | Where-Object {
        $_.Name -eq 'tesseract.exe' -or ($_.Name -match '^python' -and
            $_.CommandLine -match '(?i)\bocr_worker\b|\b(?:replay_with_progress|profile_eval|(?:native_)?recognition_gate[\w]*|baseline_run|run_eval|stress_run|wiring_run|claude_verify)\.py\b')
    }
}

function Test-CaptureLicense {
    $busy = @(Get-DemoRecognitionWorkers) + @(Get-CimInstance Win32_Process | Where-Object {
        $_.Name -in @('Capture.exe','pstswp.exe') -or ($_.Name -match '^tclsh' -and $_.CommandLine -match '(?i)orcad|capture|orDb')
    })
    if ($busy.Count) { throw ('Capture licence probe waits for recognition and Capture jobs. Active PID(s) ' + ($busy.ProcessId -join ', ') + '.') }

    $roots = @((Get-DemoSetting 'ORCAD_ROOT'), (Get-DemoSetting 'CDSROOT'))
    $bin = $roots | Where-Object { $_ } | ForEach-Object { Join-Path $_ 'tools\bin' } | Where-Object {
        (Test-Path -LiteralPath (Join-Path $_ 'Capture.exe') -PathType Leaf) -and
        (Test-Path -LiteralPath (Join-Path $_ 'tclsh.exe') -PathType Leaf) -and
        (Test-Path -LiteralPath (Join-Path $_ 'orDb_Dll_Tcl64.dll') -PathType Leaf)
    } | Select-Object -First 1
    if (!$bin) { throw 'Set ORCAD_ROOT in backend/.env to the installed Capture root.' }

    # Use the same licensed Capture database API as the app, on a throwaway copy.
    $fixture = Join-Path $PSScriptRoot 'eval\results\codex-layout-stable\api-smoke\orcad\smoke-1792306248.DSN'
    $work = Join-Path ([IO.Path]::GetTempPath()) ('decad-preflight-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $work | Out-Null
    $testDesign = Join-Path $work 'license-check.DSN'
    Copy-Item -LiteralPath $fixture -Destination $testDesign

    $settings = New-Object System.Diagnostics.ProcessStartInfo
    $settings.FileName = Join-Path $bin 'tclsh.exe'
    $dump = Join-Path $repository 'backend\app\orcad_dump.tcl'
    $dll = Join-Path $bin 'orDb_Dll_Tcl64.dll'
    $settings.Arguments = '"{0}" "{1}" "{2}"' -f $dump, $dll, $testDesign
    $settings.WorkingDirectory = $work
    $settings.UseShellExecute = $false
    $settings.CreateNoWindow = $true
    $settings.RedirectStandardOutput = $true
    $settings.RedirectStandardError = $true
    $settings.EnvironmentVariables['CDSROOT'] = Split-Path -Parent (Split-Path -Parent $bin)
    $settings.EnvironmentVariables['PATH'] = "$bin;$env:PATH"

    $reader = [Diagnostics.Process]::Start($settings)
    try {
        $stdout = $reader.StandardOutput.ReadToEndAsync()
        $stderr = $reader.StandardError.ReadToEndAsync()
        if (!$reader.WaitForExit(30000)) {
            $reader.Kill()
            throw 'Capture did not finish opening the test DSN within 30 s.'
        }
        $output = $stdout.Result
        if ($reader.ExitCode -ne 0 -or $output -notmatch '(?m)^DONE\s*$' -or $output -match '(?m)^ERROR\b') {
            $diagnostic = (($stderr.Result + "`n" + $output) -split '\r?\n' | Where-Object { $_.Trim() } | Select-Object -First 3) -join ' '
            throw "Capture could not open and close the test DSN. $diagnostic"
        }
        'Licensed Capture reader opened and closed a test DSN.'
    } finally {
        $reader.Dispose()
    }
}

$checks = @(
    Test-DemoCheck 'Backend 8100' {
        $health = Invoke-RestMethod 'http://127.0.0.1:8100/health' -TimeoutSec 10
        if ($health.status -ne 'ready') { throw 'DeCad /health did not report ready.' }
        '/health reports ready.'
    }
    Test-DemoCheck 'Frontend 3100' {
        $response = Invoke-WebRequest 'http://localhost:3100/manifest.webmanifest' -UseBasicParsing -TimeoutSec 10
        $content = $response.Content
        if ($content -is [byte[]]) { $content = [Text.Encoding]::UTF8.GetString($content) }
        $manifest = ConvertFrom-Json -InputObject $content
        if (!$manifest.name -or $manifest.name -notmatch 'DeCad') { throw 'The DeCad web manifest was not returned.' }
        "$($manifest.name) web app is responding."
    }
    Test-DemoCheck 'NVIDIA GPU' {
        $smi = Get-Command nvidia-smi.exe -CommandType Application -ErrorAction SilentlyContinue
        if (!$smi) { throw 'nvidia-smi.exe was not found.' }
        $devices = & $smi.Source --query-gpu=name,driver_version --format=csv,noheader
        if ($LASTEXITCODE -ne 0 -or !$devices) { throw 'nvidia-smi did not report an available NVIDIA GPU.' }
        $devices -join ' / '
    }
    Test-DemoCheck 'Free RAM > 3 GB' {
        $free = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory * 1KB / 1e9
        $detail = '{0:F2} GB free' -f $free
        if ($free -le 3) { throw "$detail. Close unused apps and wait for recognition to finish." }
        $detail
    }
    Test-DemoCheck 'OrCAD licence' { Test-CaptureLicense }
    Test-DemoCheck 'KiCad CLI' {
        $configured = Get-DemoSetting 'KICAD_CLI'
        $install = Get-DemoSetting 'S2SDN_KICAD_DIR'
        $onPath = Get-Command kicad-cli.exe -CommandType Application -ErrorAction SilentlyContinue
        $candidates = @($configured, $onPath.Source)
        if ($install) { $candidates += Join-Path $install 'bin\kicad-cli.exe' }
        $cli = $candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
        if (!$cli) { throw 'kicad-cli.exe was not found on PATH or in the configured KiCad installation.' }
        $version = & $cli version
        if ($LASTEXITCODE -ne 0 -or !$version) { throw "KiCad CLI could not report its version from $cli." }
        "$version ($cli)"
    }
    Test-DemoCheck 'OCR workers' {
        $workers = @(Get-DemoRecognitionWorkers)
        if ($workers.Count) { throw ('Recognition is active in PID(s) ' + ($workers.ProcessId -join ', ') + '. Wait for it to finish.') }
        $vision = $null
        try { $vision = Invoke-RestMethod 'http://127.0.0.1:8100/vision/status' -TimeoutSec 5 } catch { }
        if ($vision.busy) { throw 'The backend is processing a recognition request.' }
        'No active OCR workers found.'
    }
)

$passed = @($checks | Where-Object { $_ }).Count
Write-Host "Demo preflight - $passed/$($checks.Count) checks passed."
if ($passed -ne $checks.Count) { exit 1 }
exit 0
