Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script:LauncherRoot = $PSScriptRoot
$script:LauncherScript = Join-Path $script:LauncherRoot "Agrimart-Launcher.ps1"

. $script:LauncherScript -DotSourceOnly

$script:PassCount = 0
$script:FailCount = 0

function Assert-Equal {
    param(
        $Expected,
        $Actual,
        [Parameter(Mandatory = $true)][string]$Label
    )
    if ($Expected -eq $Actual) {
        $script:PassCount++
        Write-Host ("[PASS] {0}" -f $Label) -ForegroundColor Green
    } else {
        $script:FailCount++
        Write-Host ("[FAIL] {0} (Expected: '{1}', Actual: '{2}')" -f $Label, $Expected, $Actual) -ForegroundColor Red
    }
}

function Assert-Contains {
    param(
        [AllowEmptyString()][string]$Text,
        [Parameter(Mandatory = $true)][string]$Needle,
        [Parameter(Mandatory = $true)][string]$Label
    )
    if ($Text -and $Text.Contains($Needle)) {
        $script:PassCount++
        Write-Host ("[PASS] {0}" -f $Label) -ForegroundColor Green
    } else {
        $script:FailCount++
        Write-Host ("[FAIL] {0} (Missing substring: '{1}' in '{2}')" -f $Label, $Needle, $Text) -ForegroundColor Red
    }
}

function Get-FreeLoopbackPort {
    $l = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, 0)
    $l.Start()
    $port = ([System.Net.IPEndPoint]$l.LocalEndpoint).Port
    $l.Stop()
    return $port
}

function Start-LoopbackHttpStub {
    param(
        [int]$StatusCode = 200,
        [string]$StatusText = "OK",
        [string]$Body = '{"status":"ready"}',
        [int]$DelayMs = 0
    )

    $listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port

    $rs = [runspacefactory]::CreateRunspace()
    $rs.Open()
    $ps = [powershell]::Create()
    $ps.Runspace = $rs
    [void]$ps.AddScript({
        param($Listener, $StatusCode, $StatusText, $Body, $DelayMs)
        try {
            $client = $Listener.AcceptTcpClient()
            try {
                $stream = $client.GetStream()
                $buf = New-Object byte[] 2048
                if ($stream.CanRead) {
                    $stream.ReadTimeout = 1000
                    try { $null = $stream.Read($buf, 0, $buf.Length) } catch {}
                }
                if ($DelayMs -gt 0) {
                    Start-Sleep -Milliseconds $DelayMs
                }
                $bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($Body)
                $header = "HTTP/1.1 $StatusCode $StatusText`r`nContent-Type: application/json`r`nContent-Length: $($bodyBytes.Length)`r`nConnection: close`r`n`r`n"
                $headerBytes = [System.Text.Encoding]::ASCII.GetBytes($header)
                $stream.Write($headerBytes, 0, $headerBytes.Length)
                $stream.Write($bodyBytes, 0, $bodyBytes.Length)
                $stream.Flush()
            } finally {
                $client.Close()
            }
        } catch {
            # Listener closed or client disconnected cleanly after timeout test.
        }
    }).AddArgument($listener).AddArgument($StatusCode).AddArgument($StatusText).AddArgument($Body).AddArgument($DelayMs)

    $handle = $ps.BeginInvoke()
    return [PSCustomObject]@{
        Port     = $port
        Url      = "http://127.0.0.1:$port/api/v1/health/ready"
        Listener = $listener
        PowerShell = $ps
        Runspace = $rs
        Handle   = $handle
    }
}

function Stop-LoopbackHttpStub {
    param($Stub)
    try { $Stub.Listener.Stop() } catch {}
    try {
        if ($Stub.Handle) {
            $null = $Stub.Handle.AsyncWaitHandle.WaitOne(1500)
        }
    } catch {}
    try { $Stub.PowerShell.Dispose() } catch {}
    try { $Stub.Runspace.Close(); $Stub.Runspace.Dispose() } catch {}
}

Write-Host "=== Running Agrimart Windows Launcher Tests ===" -ForegroundColor Cyan

# 1. PowerShell 5.1 AST syntax & JSON config checks
foreach ($fileName in @("Agrimart-Launcher.ps1", "Create-Desktop-Shortcut.ps1", "Test-AgrimartLauncher.ps1")) {
    $tokens = $null
    $errors = $null
    $fullPath = Join-Path $script:LauncherRoot $fileName
    $null = [System.Management.Automation.Language.Parser]::ParseFile($fullPath, [ref]$tokens, [ref]$errors)
    Assert-Equal 0 $errors.Count "PS5.1 syntax valid: $fileName"
}
$cfg = Load-LauncherConfig
Assert-Equal "Agrimart" $cfg.appName "Load-LauncherConfig loads Agrimart branding"

# 2. Log secret sanitization
$dirtyLog = "DATABASE_URL=postgresql+psycopg://mandimitra:supersecret@localhost:5432/mandimitra Bearer abc.def.ghi RAZORPAY_KEY_SECRET=rzp_test_secret_123"
$cleanLog = Remove-SensitiveLogText -Text $dirtyLog
Assert-Equal $false ($cleanLog -match "supersecret|abc\.def\.ghi|rzp_test_secret_123") "Remove-SensitiveLogText strips secrets"

# 3. Probe state: Stopped (closed port + stopped container; 3500ms allows Windows loopback SYN reject cleanly)
$closedPort = Get-FreeLoopbackPort
$stoppedProbe = Invoke-LocalHttpProbe -Url ("http://127.0.0.1:{0}/api/v1/health/ready" -f $closedPort) -TimeoutMs 3500 -ContainerState "Stopped (exited)"
Assert-Equal $false $stoppedProbe.Ok "Stopped probe Ok is False"
Assert-Equal 0 $stoppedProbe.StatusCode "Stopped probe StatusCode is 0"
Assert-Equal $false $stoppedProbe.TimedOut "Stopped probe TimedOut is False"
Assert-Equal "Stopped" $stoppedProbe.ProbeState "Stopped probe classifies genuine stopped service"

# 4. Probe state: Starting (port warming up OR 503 during startup)
$startingClosed = Invoke-LocalHttpProbe -Url ("http://127.0.0.1:{0}/api/v1/health/ready" -f $closedPort) -TimeoutMs 3500 -ContainerState "Starting"
Assert-Equal $false $startingClosed.Ok "Starting probe (not bound) Ok is False"
Assert-Equal "Starting" $startingClosed.ProbeState "Starting probe classifies warming-up container as Starting"

$startingStub = Start-LoopbackHttpStub -StatusCode 503 -StatusText "Service Unavailable" -Body '{"status":"degraded","database":"connected","redis":"unavailable"}'
try {
    $startingHttp = Invoke-LocalHttpProbe -Url $startingStub.Url -ContainerState "Starting"
    Assert-Equal $false $startingHttp.Ok "Starting HTTP 503 Ok is False"
    Assert-Equal 503 $startingHttp.StatusCode "Starting HTTP 503 StatusCode is 503"
    Assert-Equal "Starting" $startingHttp.ProbeState "Starting HTTP 503 reports Starting"
} finally {
    Stop-LoopbackHttpStub -Stub $startingStub
}

# 5. Probe state: Healthy
$healthyStub = Start-LoopbackHttpStub -StatusCode 200 -StatusText "OK" -Body '{"status":"ready","database":"connected","redis":"connected"}'
try {
    $healthyProbe = Invoke-LocalHttpProbe -Url $healthyStub.Url -ContainerState "Healthy"
    Assert-Equal $true $healthyProbe.Ok "Healthy probe Ok is True"
    Assert-Equal 200 $healthyProbe.StatusCode "Healthy probe StatusCode is 200"
    Assert-Equal $false $healthyProbe.TimedOut "Healthy probe TimedOut is False"
    Assert-Equal "Healthy" $healthyProbe.ProbeState "Healthy probe reports Healthy"
    Assert-Contains (Format-HttpProbeStatus -Probe $healthyProbe) "Healthy (HTTP 200)" "Healthy status label accurate"
} finally {
    Stop-LoopbackHttpStub -Stub $healthyStub
}

# 6. Slow-but-valid HTTP 503 (>4s) when Redis is stopped: must NOT hit premature 4s timeout
$redisStoppedStub = Start-LoopbackHttpStub -StatusCode 503 -StatusText "Service Unavailable" -Body '{"status":"degraded","database":"connected","redis":"unavailable"}' -DelayMs 4500
try {
    $degradedProbe = Invoke-LocalHttpProbe -Url $redisStoppedStub.Url -ContainerState "Unhealthy"
    Assert-Equal $false $degradedProbe.Ok "Redis-stopped degraded probe Ok is False"
    Assert-Equal 503 $degradedProbe.StatusCode "Redis-stopped probe receives HTTP 503 after >4s delay"
    Assert-Equal $false $degradedProbe.TimedOut "Redis-stopped probe does not hit premature 4s timeout"
    Assert-Equal "Unhealthy" $degradedProbe.ProbeState "Redis-stopped probe classifies as Unhealthy"
    Assert-Contains $degradedProbe.Body '"redis":"unavailable"' "Redis-stopped probe preserves degraded response body"
    Assert-Contains (Format-HttpProbeStatus -Probe $degradedProbe) "Unhealthy (HTTP 503 - redis: unavailable)" "Degraded status label surfaces Redis failure"
} finally {
    Stop-LoopbackHttpStub -Stub $redisStoppedStub
}

# 7. Never misreport Unhealthy container as Healthy even on HTTP 200 or degraded JSON
$misleadingStub = Start-LoopbackHttpStub -StatusCode 200 -StatusText "OK" -Body '{"status":"degraded","database":"connected","redis":"unavailable"}'
try {
    $degraded200 = Invoke-LocalHttpProbe -Url $misleadingStub.Url -ContainerState "Healthy"
    Assert-Equal $false $degraded200.Ok "Degraded payload rejects Healthy even on HTTP 200"
    Assert-Equal "Unhealthy" $degraded200.ProbeState "Degraded payload reports Unhealthy"
} finally {
    Stop-LoopbackHttpStub -Stub $misleadingStub
}

$unhealthyContainerStub = Start-LoopbackHttpStub -StatusCode 200 -StatusText "OK" -Body '{"status":"ready","database":"connected","redis":"connected"}'
try {
    $unhealthyStateProbe = Invoke-LocalHttpProbe -Url $unhealthyContainerStub.Url -ContainerState "Unhealthy"
    Assert-Equal $false $unhealthyStateProbe.Ok "Unhealthy container state rejects Ok"
    Assert-Equal "Unhealthy" $unhealthyStateProbe.ProbeState "Unhealthy container never misreported as Healthy"
} finally {
    Stop-LoopbackHttpStub -Stub $unhealthyContainerStub
}

# 8. Unresponsive state: slow HTTP timeout vs refused connection while container marked Running
$hungStub = Start-LoopbackHttpStub -StatusCode 200 -StatusText "OK" -Body '{"status":"ready"}' -DelayMs 3000
try {
    $timeoutProbe = Invoke-LocalHttpProbe -Url $hungStub.Url -TimeoutMs 700 -ContainerState "Healthy"
    Assert-Equal $false $timeoutProbe.Ok "Hung probe Ok is False"
    Assert-Equal 0 $timeoutProbe.StatusCode "Hung probe StatusCode is 0"
    Assert-Equal $true $timeoutProbe.TimedOut "Hung probe TimedOut is True"
    Assert-Equal "Unresponsive" $timeoutProbe.ProbeState "Hung probe classifies as Unresponsive"
    Assert-Contains (Format-HttpProbeStatus -Probe $timeoutProbe -TimeoutMs 700) "Unresponsive (HTTP timeout after 700ms)" "Unresponsive timeout label accurate"
} finally {
    Stop-LoopbackHttpStub -Stub $hungStub
}

$runningRefused = Invoke-LocalHttpProbe -Url ("http://127.0.0.1:{0}/api/v1/health/ready" -f $closedPort) -TimeoutMs 3500 -ContainerState "Running"
Assert-Equal $false $runningRefused.TimedOut "Refused while Running TimedOut is False"
Assert-Equal "Unresponsive" $runningRefused.ProbeState "Refused while Running classifies as Unresponsive (not Stopped)"

# 9. Show-ApplicationStatus integration checks across Healthy, Starting, Unhealthy, Stopped, and Unresponsive
$statusStub = Start-LoopbackHttpStub -StatusCode 200 -StatusText "OK" -Body '{"status":"ready","database":"connected","redis":"connected"}'
try {
    function global:Test-DockerCliInstalled { return $true }
    function global:Test-DockerEngineResponding { return $true }
    function global:Test-DockerComposeAvailable { return $true }
    function global:Get-AlembicCurrentRevision { param($ComposePath) return "20261204_0007 (head)" }
    function global:Get-BackendGeminiStatus { param($ComposePath) return [PSCustomObject]@{ Checked = $true; KeySet = $true; Model = "gemini-4-hydrogen" } }
    function global:Get-ComposeServiceState {
        param($ComposePath)
        return [ordered]@{ postgres = "Healthy"; redis = "Healthy"; backend = "Healthy"; frontend = "Healthy" }
    }
    $cfgTest = $cfg.PSObject.Copy()
    $cfgTest.backendReadyUrl = $statusStub.Url
    $outHealthy = (Show-ApplicationStatus -Config $cfgTest -ComposePath (Join-Path $PSScriptRoot "..\docker-compose.yml") 6>&1 | Out-String)
    Assert-Contains $outHealthy "Backend           : Healthy" "Show-ApplicationStatus renders Backend Healthy"
    Assert-Contains $outHealthy "Backend HTTP      : Healthy (HTTP 200)" "Show-ApplicationStatus renders Backend HTTP Healthy"
    Assert-Contains $outHealthy "Gemini Config     : SET (model: gemini-4-hydrogen)" "Show-ApplicationStatus renders Gemini Config SET"
    Assert-Contains $outHealthy "Kisan Sahayak     : Configured" "Show-ApplicationStatus renders Kisan Sahayak Configured"
} finally {
    Stop-LoopbackHttpStub -Stub $statusStub
}

$startingStatusStub = Start-LoopbackHttpStub -StatusCode 503 -StatusText "Service Unavailable" -Body '{"status":"degraded"}'
try {
    function global:Get-ComposeServiceState {
        param($ComposePath)
        return [ordered]@{ postgres = "Healthy"; redis = "Healthy"; backend = "Starting"; frontend = "Starting" }
    }
    $cfgTest.backendReadyUrl = $startingStatusStub.Url
    $outStarting = (Show-ApplicationStatus -Config $cfgTest -ComposePath (Join-Path $PSScriptRoot "..\docker-compose.yml") 6>&1 | Out-String)
    Assert-Contains $outStarting "Backend           : Starting" "Show-ApplicationStatus renders Backend Starting"
    Assert-Contains $outStarting "Backend HTTP      : Starting (HTTP 503)" "Show-ApplicationStatus renders Backend HTTP Starting"
} finally {
    Stop-LoopbackHttpStub -Stub $startingStatusStub
}

$unhealthyStatusStub = Start-LoopbackHttpStub -StatusCode 503 -StatusText "Service Unavailable" -Body '{"status":"degraded","database":"connected","redis":"unavailable"}'
try {
    function global:Get-ComposeServiceState {
        param($ComposePath)
        return [ordered]@{ postgres = "Healthy"; redis = "Stopped (exited)"; backend = "Unhealthy"; frontend = "Healthy" }
    }
    $cfgTest.backendReadyUrl = $unhealthyStatusStub.Url
    $outUnhealthy = (Show-ApplicationStatus -Config $cfgTest -ComposePath (Join-Path $PSScriptRoot "..\docker-compose.yml") 6>&1 | Out-String)
    Assert-Contains $outUnhealthy "Redis             : Stopped (exited)" "Show-ApplicationStatus renders Redis Stopped"
    Assert-Contains $outUnhealthy "Backend HTTP      : Unhealthy (HTTP 503 - redis: unavailable)" "Show-ApplicationStatus renders Backend HTTP Unhealthy with Redis detail"
} finally {
    Stop-LoopbackHttpStub -Stub $unhealthyStatusStub
}

function global:Get-ComposeServiceState {
    param($ComposePath)
    return [ordered]@{ postgres = "Healthy"; redis = "Healthy"; backend = "Stopped (exited)"; frontend = "Healthy" }
}
$cfgTest.backendReadyUrl = "http://127.0.0.1:$closedPort/api/v1/health/ready"
$outStopped = (Show-ApplicationStatus -Config $cfgTest -ComposePath (Join-Path $PSScriptRoot "..\docker-compose.yml") 6>&1 | Out-String)
Assert-Contains $outStopped "Backend           : Stopped (exited)" "Show-ApplicationStatus renders Backend Stopped"
Assert-Contains $outStopped "Backend HTTP      : Stopped" "Show-ApplicationStatus renders Backend HTTP Stopped"

function global:Get-ComposeServiceState {
    param($ComposePath)
    return [ordered]@{ postgres = "Healthy"; redis = "Healthy"; backend = "Running"; frontend = "Healthy" }
}
function global:Get-BackendGeminiStatus { param($ComposePath) return [PSCustomObject]@{ Checked = $true; KeySet = $false; Model = "gemini-4-hydrogen" } }
$outUnresponsive = (Show-ApplicationStatus -Config $cfgTest -ComposePath (Join-Path $PSScriptRoot "..\docker-compose.yml") 6>&1 | Out-String)
Assert-Contains $outUnresponsive "Backend HTTP      : Unresponsive (connection failed while running)" "Show-ApplicationStatus renders Backend HTTP Unresponsive"
Assert-Contains $outUnresponsive "Gemini Config     : MISSING" "Show-ApplicationStatus renders Gemini Config MISSING"

# 10. Read-DotEnvSummary and Ensure-RootEnvFile safety checks (never expose or overwrite secrets)
$tempEnvDir = Join-Path ([System.IO.Path]::GetTempPath()) ("agrimart_env_test_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tempEnvDir -Force | Out-Null
try {
    $tempExample = Join-Path $tempEnvDir ".env.example"
    $tempEnv = Join-Path $tempEnvDir ".env"
    @(
        "APP_ENV=development"
        "GEMINI_API_KEY="
        "GEMINI_MODEL=gemini-4-hydrogen"
    ) | Set-Content -Path $tempExample -Encoding UTF8

    $declined = Ensure-RootEnvFile -EnvPath $tempEnv -ExamplePath $tempExample -AutoDecline
    Assert-Equal $false $declined.Exists "Ensure-RootEnvFile respects AutoDecline when .env missing"

    $fakeSecret = "AIzaSyTestFakeKeyDoNotExpose123"
    @(
        "APP_ENV=development"
        ("GEMINI_API_KEY=" + $fakeSecret)
        "GEMINI_MODEL=gemini-4-hydrogen"
    ) | Set-Content -Path $tempEnv -Encoding UTF8

    $existing = Ensure-RootEnvFile -EnvPath $tempEnv -ExamplePath $tempExample -AutoDecline
    Assert-Equal $true $existing.Exists "Ensure-RootEnvFile detects existing .env"
    Assert-Equal $false $existing.Created "Ensure-RootEnvFile never overwrites existing .env"

    $summarySet = Read-DotEnvSummary -EnvPath $tempEnv
    Assert-Equal $true $summarySet.GeminiApiKeySet "Read-DotEnvSummary marks non-empty GEMINI_API_KEY as SET"
    Assert-Equal "gemini-4-hydrogen" $summarySet.GeminiModel "Read-DotEnvSummary reads GEMINI_MODEL"
    Assert-Equal $false (($summarySet | Out-String).Contains($fakeSecret)) "Read-DotEnvSummary never exposes GEMINI_API_KEY value"
} finally {
    Remove-Item -Path $tempEnvDir -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host ""
Write-Host ("Launcher test summary: {0} passed, {1} failed." -f $script:PassCount, $script:FailCount) -ForegroundColor Cyan
if ($script:FailCount -gt 0) {
    exit 1
}
exit 0
