[CmdletBinding()]
param(
    [ValidateSet("", "Launch", "Stop", "Restart", "Status", "Update", "Logs", "Backup", "Restore", "OpenWeb", "OpenDocs", "Shortcut")]
    [string]$Action = "",
    [string]$ComposeFile = "",
    [string]$BackupFile = "",
    [ValidateSet("all", "backend", "frontend", "postgres", "redis")]
    [string]$LogService = "all",
    [int]$LogTail = 100,
    [switch]$FollowLogs,
    [switch]$NoBrowser,
    [switch]$RebuildImages,
    [switch]$ConfirmRestore,
    [switch]$RemoveShortcut,
    [switch]$NonInteractive,
    [switch]$DotSourceOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script:LauncherDir = $PSScriptRoot
$script:RepoRoot = Split-Path -Parent $script:LauncherDir
$script:LogDir = Join-Path $script:LauncherDir "logs"
$script:LauncherLogPath = Join-Path $script:LogDir "launcher.log"
$script:UpdateStatePath = Join-Path $script:LogDir "update-state.json"

function Write-LauncherLog {
    param(
        [string]$Message,
        [ValidateSet("INFO", "WARN", "ERROR")]
        [string]$Level = "INFO"
    )
    try {
        if (-not (Test-Path $script:LogDir)) {
            New-Item -ItemType Directory -Force -Path $script:LogDir | Out-Null
        }
        $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
        $safe = Remove-SensitiveLogText -Text $Message
        Add-Content -Path $script:LauncherLogPath -Value ("{0} | {1,-5} | {2}" -f $ts, $Level, $safe) -Encoding UTF8
    } catch {
        # Logging must never break launcher control flow.
    }
}

function Remove-SensitiveLogText {
    param([AllowEmptyString()][string]$Text)
    if ([string]::IsNullOrEmpty($Text)) {
        return ""
    }
    $clean = $Text
    $clean = [regex]::Replace($clean, '([a-zA-Z0-9+_-]+://[^:\s/@]+:)([^@\s/]+)(@)', '$1***$3')
    $clean = [regex]::Replace($clean, '(?i)(Bearer\s+)[A-Za-z0-9\-_\.]+', '$1[REDACTED]')
    $clean = [regex]::Replace($clean, '(?i)(POSTGRES_PASSWORD|PGPASSWORD|JWT_SECRET_KEY|RAZORPAY_KEY_SECRET|RAZORPAY_WEBHOOK_SECRET|RAZORPAY_KEY_ID|GEMINI_API_KEY|DATA_GOV_API_KEY)\s*[:=]\s*([^\s,;''"]+)', '$1=[REDACTED]')
    return $clean
}

function Load-LauncherConfig {
    $defaults = @{
        appName                    = "Agrimart"
        composeFile                = "docker-compose.yml"
        stagingComposeFile         = "docker-compose.staging.yml"
        frontendUrl                = "http://localhost:8080"
        backendLiveUrl             = "http://127.0.0.1:8000/api/v1/health/live"
        backendReadyUrl            = "http://127.0.0.1:8000/api/v1/health/ready"
        backendDocsUrl             = "http://localhost:8000/docs"
        proxyReadyUrl              = "http://localhost:8080/api/v1/health/ready"
        backupDir                  = "backups"
        logTailLines               = 100
        dockerStartTimeoutSeconds  = 90
        serviceHealthTimeoutSeconds = 120
        trustedGitRemote           = "origin"
        shortcutName               = "Agrimart"
    }

    foreach ($cfgName in @("config.example.json", "config.json")) {
        $cfgPath = Join-Path $script:LauncherDir $cfgName
        if (Test-Path $cfgPath) {
            try {
                $raw = Get-Content -Path $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
                foreach ($prop in $raw.PSObject.Properties) {
                    if ($null -ne $prop.Value -and "$($prop.Value)" -ne "") {
                        $defaults[$prop.Name] = $prop.Value
                    }
                }
            } catch {
                Write-LauncherLog -Level "WARN" -Message "Ignoring malformed config file '$cfgPath': $($_.Exception.Message)"
            }
        }
    }

    return [PSCustomObject]$defaults
}

function Read-DotEnvSummary {
    param(
        [string]$EnvPath = ""
    )

    if ([string]::IsNullOrWhiteSpace($EnvPath)) {
        $EnvPath = Join-Path $script:RepoRoot ".env"
    }

    $summary = @{
        HasRootEnv      = (Test-Path $EnvPath)
        EnvPath         = $EnvPath
        AppEnv          = "development"
        PaymentMode     = "test"
        PostgresUser    = "mandimitra"
        PostgresDb      = "mandimitra"
        GeminiApiKeySet = $false
        GeminiModel     = "gemini-4-hydrogen"
    }

    if (Test-Path $EnvPath) {
        foreach ($line in Get-Content -Path $EnvPath -Encoding UTF8) {
            $trimmed = $line.Trim()
            if ($trimmed -eq "" -or $trimmed.StartsWith("#")) { continue }
            $idx = $trimmed.IndexOf("=")
            if ($idx -lt 1) { continue }
            $k = $trimmed.Substring(0, $idx).Trim()
            $v = $trimmed.Substring($idx + 1).Trim().Trim('"').Trim("'")
            switch ($k) {
                "APP_ENV"       { if ($v) { $summary.AppEnv = $v.ToLowerInvariant() } }
                "PAYMENT_MODE"  { if ($v) { $summary.PaymentMode = $v.ToLowerInvariant() } }
                "POSTGRES_USER" { if ($v) { $summary.PostgresUser = $v } }
                "POSTGRES_DB"   { if ($v) { $summary.PostgresDb = $v } }
                "GEMINI_API_KEY" {
                    if (-not [string]::IsNullOrWhiteSpace($v) -and ($v -notmatch '^replace-with')) {
                        $summary.GeminiApiKeySet = $true
                    }
                }
                "GEMINI_MODEL"  { if (-not [string]::IsNullOrWhiteSpace($v)) { $summary.GeminiModel = $v } }
            }
        }
    }

    if ($env:APP_ENV) { $summary.AppEnv = $env:APP_ENV.ToLowerInvariant() }
    if ($env:PAYMENT_MODE) { $summary.PaymentMode = $env:PAYMENT_MODE.ToLowerInvariant() }
    if ($env:POSTGRES_USER) { $summary.PostgresUser = $env:POSTGRES_USER }
    if ($env:POSTGRES_DB) { $summary.PostgresDb = $env:POSTGRES_DB }
    if (-not [string]::IsNullOrWhiteSpace($env:GEMINI_API_KEY) -and ($env:GEMINI_API_KEY -notmatch '^replace-with')) {
        $summary.GeminiApiKeySet = $true
    }
    if (-not [string]::IsNullOrWhiteSpace($env:GEMINI_MODEL)) {
        $summary.GeminiModel = $env:GEMINI_MODEL.Trim()
    }
    return [PSCustomObject]$summary
}

function Ensure-RootEnvFile {
    param(
        [string]$EnvPath = "",
        [string]$ExamplePath = "",
        [switch]$AutoDecline
    )

    if ([string]::IsNullOrWhiteSpace($EnvPath)) {
        $EnvPath = Join-Path $script:RepoRoot ".env"
    }
    if ([string]::IsNullOrWhiteSpace($ExamplePath)) {
        $ExamplePath = Join-Path $script:RepoRoot ".env.example"
    }

    if (Test-Path $EnvPath) {
        return [PSCustomObject]@{ Exists = $true; Created = $false }
    }

    if (-not (Test-Path $ExamplePath)) {
        Write-Host "[WARN] Root .env and .env.example were not found. Compose defaults will be used." -ForegroundColor Yellow
        return [PSCustomObject]@{ Exists = $false; Created = $false }
    }

    Write-Host "[INFO] Root .env was not found at '$EnvPath'." -ForegroundColor Yellow
    if ($AutoDecline -or $NonInteractive) {
        Write-Host "  To enable custom secrets and Gemini AI, run: Copy-Item .env.example .env" -ForegroundColor Yellow
        return [PSCustomObject]@{ Exists = $false; Created = $false }
    }

    $ans = Read-Host "Create root .env from .env.example now (existing files are never overwritten)? [Y/n]"
    if ([string]::IsNullOrWhiteSpace($ans) -or $ans.Trim().ToLowerInvariant() -eq "y") {
        Copy-Item -Path $ExamplePath -Destination $EnvPath -Force:$false
        Write-Host "[OK] Created '$EnvPath' from .env.example." -ForegroundColor Green
        Write-Host "  Open .env locally in your editor to set GEMINI_API_KEY (never paste keys into terminal or chat)." -ForegroundColor Cyan
        Write-LauncherLog "Created root .env from .env.example."
        return [PSCustomObject]@{ Exists = $true; Created = $true }
    }

    return [PSCustomObject]@{ Exists = $false; Created = $false }
}

function Get-BackendGeminiStatus {
    param([string]$ComposePath)

    $cid = Get-ContainerIdForService -ComposePath $ComposePath -Service "backend"
    if (-not $cid) {
        return [PSCustomObject]@{ Checked = $false; KeySet = $false; Model = "" }
    }

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $py = 'import os; k=bool((os.environ.get("GEMINI_API_KEY") or "").strip()); m=(os.environ.get("GEMINI_MODEL") or "gemini-4-hydrogen").strip(); print(f"KEY={''SET'' if k else ''MISSING''}|MODEL={m}")'
        $out = & docker compose -f $ComposePath exec -T backend python -c $py 2>$null
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        if ($code -eq 0 -and $out) {
            $line = ($out | Select-Object -Last 1).Trim()
            if ($line -match '^KEY=(SET|MISSING)\|MODEL=(.+)$') {
                return [PSCustomObject]@{
                    Checked = $true
                    KeySet  = ($Matches[1] -eq "SET")
                    Model   = $Matches[2].Trim()
                }
            }
        }
    } finally {
        Pop-Location
    }

    return [PSCustomObject]@{ Checked = $false; KeySet = $false; Model = "" }
}

function Get-ResolveComposePath {
    param(
        [PSCustomObject]$Config,
        [string]$OverridePath = ""
    )
    $relOrAbs = if (-not [string]::IsNullOrWhiteSpace($OverridePath)) { $OverridePath } else { [string]$Config.composeFile }
    if ([System.IO.Path]::IsPathRooted($relOrAbs)) {
        return $relOrAbs
    }
    return (Join-Path $script:RepoRoot $relOrAbs)
}

function Get-WindowsHostInfo {
    try {
        $os = Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction Stop
        return "$($os.Caption) (Version $($os.Version), Build $($os.BuildNumber))"
    } catch {
        return [System.Environment]::OSVersion.VersionString
    }
}

function Invoke-LocalHttpProbe {
    param(
        [Parameter(Mandatory = $true)][string]$Url,
        [int]$TimeoutMs = 10000,
        [string]$ContainerState = ""
    )
    $parsedJson = $null
    try {
        $req = [System.Net.HttpWebRequest]::Create($Url)
        $req.Method = "GET"
        $req.Timeout = $TimeoutMs
        $req.ReadWriteTimeout = $TimeoutMs
        $req.Proxy = $null
        $resp = [System.Net.HttpWebResponse]$req.GetResponse()
        $body = ""
        $stream = $resp.GetResponseStream()
        if ($stream) {
            $reader = New-Object System.IO.StreamReader($stream)
            try {
                $body = $reader.ReadToEnd()
            } finally {
                $reader.Close()
            }
        }
        $code = [int]$resp.StatusCode
        $resp.Close()

        $bodyDegraded = $false
        if ($body -and $body.TrimStart().StartsWith("{")) {
            try {
                $parsedJson = $body | ConvertFrom-Json
                if ($parsedJson.PSObject.Properties["status"] -and ("$($parsedJson.status)".ToLowerInvariant() -in @("degraded", "unhealthy", "unavailable"))) {
                    $bodyDegraded = $true
                }
            } catch {}
        }

        if ($ContainerState -eq "Unhealthy" -or $bodyDegraded) {
            return [PSCustomObject]@{
                Ok = $false; StatusCode = $code; Body = $body; Error = "Service reported degraded/unhealthy state"
                ProbeState = "Unhealthy"; TimedOut = $false; Reachable = $true
            }
        }
        $ok = ($code -ge 200 -and $code -lt 400)
        $stateLabel = if ($ContainerState -eq "Starting") { "Starting" } elseif ($ok) { "Healthy" } else { "Unhealthy" }
        return [PSCustomObject]@{
            Ok = $ok; StatusCode = $code; Body = $body; Error = ""
            ProbeState = $stateLabel; TimedOut = $false; Reachable = $true
        }
    } catch [System.Net.WebException] {
        $ex = $_.Exception
        if ($ex.Response) {
            $errResp = [System.Net.HttpWebResponse]$ex.Response
            $code = [int]$errResp.StatusCode
            $errBody = ""
            try {
                $errStream = $errResp.GetResponseStream()
                if ($errStream) {
                    $errReader = New-Object System.IO.StreamReader($errStream)
                    try {
                        $errBody = $errReader.ReadToEnd()
                    } finally {
                        $errReader.Close()
                    }
                }
            } catch {}
            $errResp.Close()
            $stateLabel = if ($ContainerState -eq "Starting") { "Starting" } else { "Unhealthy" }
            return [PSCustomObject]@{
                Ok = $false; StatusCode = $code; Body = $errBody; Error = $ex.Message
                ProbeState = $stateLabel; TimedOut = $false; Reachable = $true
            }
        }

        $isTimeout = ($ex.Status -eq [System.Net.WebExceptionStatus]::Timeout)
        $isStoppedContainer = ($ContainerState -like "Stopped*")
        if ($isTimeout) {
            $stateLabel = if ($isStoppedContainer) { "Stopped" } elseif ($ContainerState -eq "Starting") { "Starting" } else { "Unresponsive" }
            return [PSCustomObject]@{
                Ok = $false; StatusCode = 0; Body = ""; Error = $ex.Message
                ProbeState = $stateLabel; TimedOut = $true; Reachable = ($stateLabel -eq "Starting")
            }
        }

        $stateLabel = if ($ContainerState -eq "Starting") {
            "Starting"
        } elseif ($ContainerState -eq "Unhealthy") {
            "Unhealthy"
        } elseif ($ContainerState -in @("Running", "Healthy")) {
            "Unresponsive"
        } else {
            "Stopped"
        }
        return [PSCustomObject]@{
            Ok = $false; StatusCode = 0; Body = ""; Error = $ex.Message
            ProbeState = $stateLabel; TimedOut = $false; Reachable = $false
        }
    } catch {
        $stateLabel = if ($ContainerState -eq "Starting") { "Starting" } elseif ($ContainerState -eq "Unhealthy") { "Unhealthy" } else { "Stopped" }
        return [PSCustomObject]@{
            Ok = $false; StatusCode = 0; Body = ""; Error = $_.Exception.Message
            ProbeState = $stateLabel; TimedOut = $false; Reachable = $false
        }
    }
}

function Format-HttpProbeStatus {
    param(
        [Parameter(Mandatory = $true)][PSCustomObject]$Probe,
        [int]$TimeoutMs = 10000
    )
    switch ($Probe.ProbeState) {
        "Healthy" {
            return ("Healthy (HTTP {0})" -f $Probe.StatusCode)
        }
        "Starting" {
            if ($Probe.StatusCode -gt 0) {
                return ("Starting (HTTP {0})" -f $Probe.StatusCode)
            }
            return "Starting (warming up)"
        }
        "Unhealthy" {
            $details = ""
            if ($Probe.Body -and $Probe.Body.TrimStart().StartsWith("{")) {
                try {
                    $j = $Probe.Body | ConvertFrom-Json
                    $parts = @()
                    if ($j.PSObject.Properties["database"] -and "$($j.database)" -ne "connected") { $parts += ("database: {0}" -f $j.database) }
                    if ($j.PSObject.Properties["redis"] -and "$($j.redis)" -notin @("connected", "not_configured")) { $parts += ("redis: {0}" -f $j.redis) }
                    if ($parts.Count -eq 0 -and $j.PSObject.Properties["status"]) { $parts += ("status: {0}" -f $j.status) }
                    if ($parts.Count -gt 0) { $details = " - " + ($parts -join ", ") }
                } catch {}
            }
            if ($Probe.StatusCode -gt 0) {
                return ("Unhealthy (HTTP {0}{1})" -f $Probe.StatusCode, $details)
            }
            return "Unhealthy"
        }
        "Unresponsive" {
            if ($Probe.TimedOut) {
                return ("Unresponsive (HTTP timeout after {0}ms)" -f $TimeoutMs)
            }
            return "Unresponsive (connection failed while running)"
        }
        default {
            return "Stopped"
        }
    }
}

function Test-DockerCliInstalled {
    $cmd = Get-Command docker -ErrorAction SilentlyContinue
    return ($null -ne $cmd)
}

function Find-DockerDesktopExecutable {
    $candidates = @(
        (Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"),
        (Join-Path $env:LocalAppData "Programs\DockerDesktop\Docker Desktop.exe")
    )
    if ($env:ProgramW6432) {
        $candidates += (Join-Path $env:ProgramW6432 "Docker\Docker\Docker Desktop.exe")
    }
    foreach ($p in $candidates | Select-Object -Unique) {
        if ($p -and (Test-Path $p)) {
            return $p
        }
    }
    return ""
}

function Test-DockerDesktopRunning {
    $proc = Get-Process -Name "Docker Desktop","com.docker.backend" -ErrorAction SilentlyContinue
    return ($null -ne $proc)
}

function Test-DockerEngineResponding {
    if (-not (Test-DockerCliInstalled)) { return $false }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $null = & docker info 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    return ($code -eq 0)
}

function Test-DockerComposeAvailable {
    if (-not (Test-DockerCliInstalled)) { return $false }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $null = & docker compose version 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    return ($code -eq 0)
}

function Ensure-DockerEngineReady {
    param([PSCustomObject]$Config)

    if (-not (Test-DockerCliInstalled)) {
        Write-Host "[ERROR] Docker CLI is not installed or not on PATH." -ForegroundColor Red
        Write-Host "Install Docker Desktop (with WSL2 backend) from https://www.docker.com/products/docker-desktop/" -ForegroundColor Yellow
        return $false
    }

    if (Test-DockerEngineResponding) {
        return $true
    }

    $ddExe = Find-DockerDesktopExecutable
    if ([string]::IsNullOrWhiteSpace($ddExe)) {
        Write-Host "[ERROR] Docker Engine is not responding and Docker Desktop executable was not found." -ForegroundColor Red
        Write-Host "Start Docker Desktop manually or verify your WSL2 Docker daemon is active." -ForegroundColor Yellow
        return $false
    }

    if (-not (Test-DockerDesktopRunning)) {
        Write-Host "Starting Docker Desktop..." -ForegroundColor Cyan
        Write-LauncherLog "Starting Docker Desktop executable."
        Start-Process -FilePath $ddExe | Out-Null
    } else {
        Write-Host "Docker Desktop process is active; waiting for Docker Engine readiness..." -ForegroundColor Cyan
    }

    $timeoutSec = [int]$Config.dockerStartTimeoutSeconds
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-DockerEngineResponding) {
            Write-Host "Docker Engine is ready." -ForegroundColor Green
            return $true
        }
        Write-Host -NoNewline "."
        Start-Sleep -Seconds 2
    }

    Write-Host ""
    Write-Host "[ERROR] Timed out after ${timeoutSec}s waiting for Docker Engine." -ForegroundColor Red
    Write-Host "Remediation: Open Docker Desktop UI, verify WSL2 integration is enabled, and retry." -ForegroundColor Yellow
    return $false
}

function Test-RequiredProjectFiles {
    param([string]$ComposePath)

    $required = @(
        $ComposePath,
        (Join-Path $script:RepoRoot "backend\Dockerfile"),
        (Join-Path $script:RepoRoot "frontend\Dockerfile"),
        (Join-Path $script:RepoRoot ".env.example"),
        (Join-Path $script:RepoRoot "backend\.env.example"),
        (Join-Path $script:RepoRoot "frontend\.env.example")
    )

    $missing = New-Object System.Collections.ArrayList
    foreach ($f in $required) {
        if (-not (Test-Path $f)) {
            $null = $missing.Add($f)
        }
    }
    return [PSCustomObject]@{
        Ok      = ($missing.Count -eq 0)
        Missing = @($missing)
    }
}

function Test-ComposeConfiguration {
    param([string]$ComposePath)

    if (-not (Test-Path $ComposePath)) {
        return [PSCustomObject]@{ Valid = $false; Error = "Compose file not found: $ComposePath" }
    }

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $out = & docker compose -f $ComposePath config -q 2>&1
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        if ($code -ne 0) {
            return [PSCustomObject]@{ Valid = $false; Error = (Remove-SensitiveLogText -Text ($out -join "`n")) }
        }
        return [PSCustomObject]@{ Valid = $true; Error = "" }
    } finally {
        Pop-Location
    }
}

function Get-ComposeServiceState {
    param([string]$ComposePath)

    $services = [ordered]@{
        postgres = "Stopped"
        redis    = "Stopped"
        backend  = "Stopped"
        frontend = "Stopped"
    }

    if (-not (Test-DockerEngineResponding) -or -not (Test-Path $ComposePath)) {
        return $services
    }

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $lines = & docker compose -f $ComposePath ps --all --format "{{.Service}}|{{.State}}|{{.Health}}" 2>&1
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        if ($code -ne 0) {
            return $services
        }
        foreach ($line in $lines) {
            $parts = "$line".Split("|")
            if ($parts.Count -ge 2) {
                $svc = $parts[0].Trim()
                $state = $parts[1].Trim().ToLowerInvariant()
                $health = if ($parts.Count -ge 3) { $parts[2].Trim().ToLowerInvariant() } else { "" }
                if ($services.Contains($svc)) {
                    if ($state -eq "running") {
                        if ($health -eq "healthy") { $services[$svc] = "Healthy" }
                        elseif ($health -eq "unhealthy") { $services[$svc] = "Unhealthy" }
                        elseif ($health -eq "starting") { $services[$svc] = "Starting" }
                        else { $services[$svc] = "Running" }
                    } elseif ($state -eq "exited" -or $state -eq "created" -or $state -eq "dead") {
                        $services[$svc] = "Stopped ($state)"
                    } else {
                        $services[$svc] = $state
                    }
                }
            }
        }
        return $services
    } finally {
        Pop-Location
    }
}

function Get-ContainerIdForService {
    param(
        [string]$ComposePath,
        [string]$Service
    )
    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $cid = (& docker compose -f $ComposePath ps -q $Service 2>$null | Select-Object -First 1)
        $ErrorActionPreference = $prev
        if ($cid) { return "$cid".Trim() }
        return ""
    } finally {
        Pop-Location
    }
}

function Get-AlembicCurrentRevision {
    param([string]$ComposePath)

    $backendCid = Get-ContainerIdForService -ComposePath $ComposePath -Service "backend"
    if ([string]::IsNullOrWhiteSpace($backendCid)) {
        return "Unavailable (backend stopped)"
    }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $out = & docker exec $backendCid python -m alembic current 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($code -ne 0) {
        return "Unavailable"
    }
    $headLine = ($out | Where-Object { "$_" -match '^\w+' -and "$_" -notmatch '^INFO\s' } | Select-Object -Last 1)
    if ($headLine) { return "$headLine".Trim() }
    return "Unknown"
}

function Ensure-BackendMigrations {
    param([string]$ComposePath)

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $out = & docker compose -f $ComposePath exec -T backend python -m alembic upgrade head 2>&1
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        if ($code -ne 0) {
            return [PSCustomObject]@{ Ok = $false; Output = (Remove-SensitiveLogText -Text ($out -join "`n")) }
        }
        return [PSCustomObject]@{ Ok = $true; Output = ($out -join "`n") }
    } finally {
        Pop-Location
    }
}

function Show-ApplicationStatus {
    param(
        [PSCustomObject]$Config,
        [string]$ComposePath
    )

    $envSummary = Read-DotEnvSummary
    $dockerCli = Test-DockerCliInstalled
    $engineUp = Test-DockerEngineResponding
    $composeOk = Test-DockerComposeAvailable
    $svc = Get-ComposeServiceState -ComposePath $ComposePath
    $alembicRev = if ($svc["backend"] -in @("Healthy", "Running", "Starting")) { Get-AlembicCurrentRevision -ComposePath $ComposePath } else { "Unavailable (backend stopped)" }
    $backendProbeLabel = "Stopped"
    if ($engineUp) {
        $probeTimeoutMs = if ($svc["backend"] -like "Stopped*") { 3500 } else { 10000 }
        $beProbe = Invoke-LocalHttpProbe -Url $Config.backendReadyUrl -TimeoutMs $probeTimeoutMs -ContainerState $svc["backend"]
        $backendProbeLabel = Format-HttpProbeStatus -Probe $beProbe -TimeoutMs $probeTimeoutMs
    }
    $docsEnabled = ($envSummary.AppEnv -in @("development", "test"))
    $containerGemini = if ($svc["backend"] -in @("Healthy", "Running")) {
        Get-BackendGeminiStatus -ComposePath $ComposePath
    } else {
        [PSCustomObject]@{ Checked = $false; KeySet = $false; Model = "" }
    }
    $geminiKeySet = if ($containerGemini.Checked) { $containerGemini.KeySet } else { $envSummary.GeminiApiKeySet }
    $geminiModel = if ($containerGemini.Checked -and $containerGemini.Model) { $containerGemini.Model } else { $envSummary.GeminiModel }
    $geminiStatusLabel = if ($geminiKeySet) {
        "SET (model: $geminiModel)"
    } else {
        "MISSING (set GEMINI_API_KEY in root .env; model: $geminiModel)"
    }
    $kisanSahayakLabel = if ($svc["backend"] -notin @("Healthy", "Running")) {
        if ($geminiKeySet) { "Key configured (backend stopped)" } else { "Unavailable (backend stopped; GEMINI_API_KEY missing)" }
    } elseif ($geminiKeySet) {
        "Configured (API key present; live Gemini connectivity verified on chat)"
    } else {
        "Rule-based fallback active (set GEMINI_API_KEY in root .env for live Gemini AI)"
    }

    Write-Host ""
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "        AGRIMART SYSTEM STATUS" -ForegroundColor White
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host ("Host OS           : {0}" -f (Get-WindowsHostInfo))
    Write-Host ("Project Directory : {0}" -f $script:RepoRoot)
    Write-Host ("Compose File      : {0}" -f $ComposePath)
    Write-Host ("Root .env File    : {0}" -f $(if ($envSummary.HasRootEnv) { "Present" } else { "Missing (using Compose defaults)" }))
    Write-Host ("Docker Engine     : {0}" -f $(if (-not $dockerCli) { "Not installed" } elseif ($engineUp) { "Running" } else { "Stopped" }))
    Write-Host ("Docker Compose    : {0}" -f $(if ($composeOk) { "Available" } else { "Unavailable" }))
    Write-Host "----------------------------------------" -ForegroundColor DarkGray
    Write-Host ("PostgreSQL        : {0}" -f $svc["postgres"])
    Write-Host ("Redis             : {0}" -f $svc["redis"])
    Write-Host ("Backend           : {0}" -f $svc["backend"])
    Write-Host ("Backend HTTP      : {0}" -f $backendProbeLabel)
    Write-Host ("Frontend          : {0}" -f $svc["frontend"])
    Write-Host ("Alembic Revision  : {0}" -f $alembicRev)
    Write-Host "----------------------------------------" -ForegroundColor DarkGray
    Write-Host ("App Environment   : {0}" -f $envSummary.AppEnv)
    Write-Host ("Payment Mode      : {0} (live payments disabled)" -f $envSummary.PaymentMode)
    Write-Host ("Gemini Config     : {0}" -f $geminiStatusLabel)
    Write-Host ("Kisan Sahayak     : {0}" -f $kisanSahayakLabel)
    Write-Host ("Frontend URL      : {0}" -f $Config.frontendUrl)
    Write-Host ("Backend URL       : http://localhost:8000")
    Write-Host ("Backend Ready URL : {0}" -f $Config.backendReadyUrl)
    if ($docsEnabled) {
        Write-Host ("API Docs URL      : {0}" -f $Config.backendDocsUrl)
    }
    Write-Host "========================================" -ForegroundColor Cyan
}

function Get-LatestSourceWriteTimeUtc {
    param(
        [string]$DirectoryPath,
        [string[]]$ExcludedDirs
    )

    $latest = [datetime]::MinValue
    if (-not (Test-Path $DirectoryPath)) {
        return $latest
    }

    $excludeRegex = ($ExcludedDirs | ForEach-Object { [regex]::Escape($_) }) -join "|"
    $items = Get-ChildItem -Path $DirectoryPath -Recurse -File -ErrorAction SilentlyContinue | Where-Object {
        [string]::IsNullOrEmpty($excludeRegex) -or ($_.FullName -notmatch "[\\/]($excludeRegex)([\\/]|$)")
    }
    foreach ($f in $items) {
        if ($f.LastWriteTimeUtc -gt $latest) {
            $latest = $f.LastWriteTimeUtc
        }
    }
    return $latest
}

function Get-StaleComposeAppServices {
    param(
        [string]$ComposePath
    )

    $targets = @(
        @{ Service = "backend"; Image = "agrimart-backend:latest"; Dir = (Join-Path $script:RepoRoot "backend"); Exclude = @(".venv", "venv", "__pycache__", ".pytest_cache", "uploads") },
        @{ Service = "frontend"; Image = "agrimart-frontend:latest"; Dir = (Join-Path $script:RepoRoot "frontend"); Exclude = @("node_modules", "dist", ".vite") }
    )

    $composeWriteUtc = if (Test-Path $ComposePath) { (Get-Item $ComposePath).LastWriteTimeUtc } else { [datetime]::MinValue }
    $stale = @()

    foreach ($t in $targets) {
        $createdRaw = & docker image inspect $t.Image --format "{{.Created}}" 2>$null
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($createdRaw)) {
            $stale += $t.Service
            continue
        }
        try {
            $imgCreatedUtc = ([datetimeoffset]::Parse("$createdRaw".Trim())).UtcDateTime
        } catch {
            $stale += $t.Service
            continue
        }
        $latestSrcUtc = Get-LatestSourceWriteTimeUtc -DirectoryPath $t.Dir -ExcludedDirs $t.Exclude
        if ($latestSrcUtc -gt $imgCreatedUtc -or $composeWriteUtc -gt $imgCreatedUtc) {
            $stale += $t.Service
        }
    }

    return $stale
}

function Invoke-LaunchAgrimart {
    param(
        [PSCustomObject]$Config,
        [string]$ComposePath,
        [switch]$Rebuild,
        [switch]$NoBrowserPrompt
    )

    Write-Host ""
    Write-Host "Preflight checks for Agrimart..." -ForegroundColor Cyan
    Write-Host ("Windows Host: {0}" -f (Get-WindowsHostInfo))

    $fileCheck = Test-RequiredProjectFiles -ComposePath $ComposePath
    if (-not $fileCheck.Ok) {
        Write-Host "[ERROR] Missing required project files:" -ForegroundColor Red
        foreach ($m in $fileCheck.Missing) { Write-Host "  - $m" -ForegroundColor Red }
        return 1
    }

    $null = Ensure-RootEnvFile
    $envSummary = Read-DotEnvSummary
    if (-not $envSummary.GeminiApiKeySet) {
        Write-Host "[WARN] GEMINI_API_KEY is not configured in root .env (status: MISSING)." -ForegroundColor Yellow
        Write-Host "  Kisan Sahayak will use deterministic rule-based fallback until GEMINI_API_KEY is set in root .env." -ForegroundColor Yellow
    } else {
        Write-Host ("[OK] GEMINI_API_KEY is configured (status: SET, model: {0})." -f $envSummary.GeminiModel) -ForegroundColor Green
    }
    if (($ComposePath -like "*staging*") -and (-not $envSummary.HasRootEnv) -and (-not $env:POSTGRES_PASSWORD -or -not $env:JWT_SECRET_KEY)) {
        Write-Host "[ERROR] Staging environment variables are not configured." -ForegroundColor Red
        Write-Host "Copy .env.example to .env and populate POSTGRES_PASSWORD and JWT_SECRET_KEY (32+ chars)." -ForegroundColor Yellow
        return 1
    }

    if (-not (Ensure-DockerEngineReady -Config $Config)) {
        return 1
    }

    if (-not (Test-DockerComposeAvailable)) {
        Write-Host "[ERROR] 'docker compose' v2 plugin is unavailable." -ForegroundColor Red
        return 1
    }

    $cfgCheck = Test-ComposeConfiguration -ComposePath $ComposePath
    if (-not $cfgCheck.Valid) {
        Write-Host "[ERROR] Invalid Docker Compose / environment configuration:" -ForegroundColor Red
        Write-Host $cfgCheck.Error -ForegroundColor Yellow
        return 1
    }

    [string[]]$staleServices = if ($Rebuild.IsPresent) { @("backend", "frontend") } else { @(Get-StaleComposeAppServices -ComposePath $ComposePath | Where-Object { -not [string]::IsNullOrWhiteSpace("$_") }) }
    $currentSvc = Get-ComposeServiceState -ComposePath $ComposePath
    if (@($staleServices).Count -eq 0 -and $currentSvc["postgres"] -eq "Healthy" -and $currentSvc["redis"] -eq "Healthy" -and $currentSvc["backend"] -eq "Healthy" -and $currentSvc["frontend"] -eq "Healthy") {
        $probeReady = Invoke-LocalHttpProbe -Url $Config.proxyReadyUrl
        if ($probeReady.Ok) {
            Write-Host "Agrimart is already running and healthy with up-to-date images." -ForegroundColor Green
            Show-ApplicationStatus -Config $Config -ComposePath $ComposePath
            return 0
        }
    }

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $needBuild = (@($staleServices).Count -gt 0)

        Write-LauncherLog ("Launching Compose stack (ComposeFile={0}, Build={1}, StaleServices={2})." -f $ComposePath, $needBuild, ($staleServices -join ","))
        if ($needBuild) {
            Write-Host ("Rebuilding updated service(s): {0}..." -f ($staleServices -join ", ")) -ForegroundColor Cyan
            $upOut = & docker compose -f $ComposePath up -d --build --no-deps $staleServices 2>&1
            if ($LASTEXITCODE -eq 0) {
                # Ensure postgres/redis/other services are also started if currently stopped.
                $upOut2 = & docker compose -f $ComposePath up -d 2>&1
                $upOut = @($upOut) + @($upOut2)
            }
        } else {
            Write-Host "Starting Agrimart containers..." -ForegroundColor Cyan
            $upOut = & docker compose -f $ComposePath up -d 2>&1
        }
        $upCode = $LASTEXITCODE
        $ErrorActionPreference = $prev

        if ($upCode -ne 0) {
            $joined = Remove-SensitiveLogText -Text ($upOut -join "`n")
            Write-Host "[ERROR] Failed to start Agrimart containers:" -ForegroundColor Red
            Write-Host $joined -ForegroundColor Yellow
            if ($joined -match "x509: certificate signed by unknown authority") {
                Write-Host ""
                Write-Host "TLS Proxy Remediation:" -ForegroundColor Cyan
                Write-Host "Docker Desktop could not verify the upstream TLS certificate through a local proxy." -ForegroundColor Yellow
                Write-Host "Disable Docker Desktop's manual proxy or install your organization's trusted root CA." -ForegroundColor Yellow
                Write-Host "Do NOT disable TLS verification." -ForegroundColor Yellow
            }
            Write-LauncherLog -Level "ERROR" -Message "Compose startup failed: $joined"
            return 1
        }
    } finally {
        Pop-Location
    }

    $timeoutSec = [int]$Config.serviceHealthTimeoutSeconds
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    $ready = $false
    Write-Host "Waiting for PostgreSQL, Redis, migrations, Backend, and Frontend readiness..." -ForegroundColor Cyan

    $migrated = $false
    while ((Get-Date) -lt $deadline) {
        $svc = Get-ComposeServiceState -ComposePath $ComposePath
        if ($svc["postgres"] -eq "Unhealthy" -or $svc["redis"] -eq "Unhealthy" -or $svc["backend"] -eq "Unhealthy" -or $svc["frontend"] -eq "Unhealthy") {
            Write-Host ""
            Write-Host "[ERROR] A required service reported Unhealthy state:" -ForegroundColor Red
            Show-ApplicationStatus -Config $Config -ComposePath $ComposePath
            return 1
        }

        if ($svc["postgres"] -eq "Healthy" -and $svc["redis"] -eq "Healthy" -and ($svc["backend"] -in @("Healthy", "Running"))) {
            if (-not $migrated) {
                $mig = Ensure-BackendMigrations -ComposePath $ComposePath
                if ($mig.Ok) {
                    $migrated = $true
                }
            }
            if ($migrated -and $svc["backend"] -eq "Healthy" -and $svc["frontend"] -eq "Healthy") {
                $beReady = Invoke-LocalHttpProbe -Url $Config.backendReadyUrl
                $feRoot = Invoke-LocalHttpProbe -Url $Config.frontendUrl
                $feProxy = Invoke-LocalHttpProbe -Url $Config.proxyReadyUrl
                if ($beReady.Ok -and $feRoot.Ok -and $feProxy.Ok) {
                    $ready = $true
                    break
                }
            }
        }
        Start-Sleep -Seconds 2
    }

    if (-not $ready) {
        Write-Host ""
        Write-Host "[ERROR] Timed out waiting for full Agrimart readiness." -ForegroundColor Red
        Show-ApplicationStatus -Config $Config -ComposePath $ComposePath
        return 1
    }

    Write-Host ""
    Write-Host "Agrimart launched cleanly and passed all readiness checks!" -ForegroundColor Green
    Show-ApplicationStatus -Config $Config -ComposePath $ComposePath
    Write-LauncherLog "Agrimart launched and passed health + readiness probes."

    if (-not $NoBrowserPrompt -and -not $NonInteractive) {
        $ans = Read-Host "Open $($Config.frontendUrl) in default browser now? [Y/n]"
        if ([string]::IsNullOrWhiteSpace($ans) -or $ans.Trim().ToLowerInvariant() -eq "y") {
            Start-Process $Config.frontendUrl | Out-Null
        }
    }
    return 0
}

function Invoke-StopAgrimart {
    param([string]$ComposePath)

    if (-not (Test-DockerEngineResponding)) {
        Write-Host "[ERROR] Docker Engine is not running." -ForegroundColor Red
        return 1
    }

    Write-Host "Stopping Agrimart containers cleanly (preserving PostgreSQL database volume)..." -ForegroundColor Cyan
    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        # Explicitly use 'stop' (never 'down -v') so named PostgreSQL volumes & user data remain intact.
        $out = & docker compose -f $ComposePath stop 2>&1
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        if ($code -ne 0) {
            Write-Host "[ERROR] Failed stopping stack: $($out -join "`n")" -ForegroundColor Red
            return 1
        }
    } finally {
        Pop-Location
    }

    Write-Host "Agrimart containers stopped cleanly. Database volume preserved." -ForegroundColor Green
    Write-LauncherLog "Stopped Agrimart Compose containers cleanly (volume preserved)."
    return 0
}

function Invoke-RestartAgrimart {
    param(
        [PSCustomObject]$Config,
        [string]$ComposePath
    )

    if (-not (Ensure-DockerEngineReady -Config $Config)) {
        return 1
    }

    $cfgCheck = Test-ComposeConfiguration -ComposePath $ComposePath
    if (-not $cfgCheck.Valid) {
        Write-Host "[ERROR] Invalid Compose configuration: $($cfgCheck.Error)" -ForegroundColor Red
        return 1
    }

    Write-Host "Restarting Agrimart containers safely without rebuilding images..." -ForegroundColor Cyan
    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $out = & docker compose -f $ComposePath restart 2>&1
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        if ($code -ne 0) {
            Write-Host "[ERROR] Restart failed: $(Remove-SensitiveLogText -Text ($out -join "`n"))" -ForegroundColor Red
            return 1
        }
    } finally {
        Pop-Location
    }

    $deadline = (Get-Date).AddSeconds([int]$Config.serviceHealthTimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $svc = Get-ComposeServiceState -ComposePath $ComposePath
        if ($svc["postgres"] -eq "Healthy" -and $svc["redis"] -eq "Healthy" -and $svc["backend"] -eq "Healthy" -and $svc["frontend"] -eq "Healthy") {
            $beReady = Invoke-LocalHttpProbe -Url $Config.backendReadyUrl
            $feProxy = Invoke-LocalHttpProbe -Url $Config.proxyReadyUrl
            if ($beReady.Ok -and $feProxy.Ok) {
                Write-Host "Agrimart restarted and all readiness checks passed." -ForegroundColor Green
                Show-ApplicationStatus -Config $Config -ComposePath $ComposePath
                Write-LauncherLog "Restarted Agrimart Compose stack and verified readiness."
                return 0
            }
        }
        Start-Sleep -Seconds 2
    }

    Write-Host "[ERROR] Timed out waiting for Agrimart readiness after restart." -ForegroundColor Red
    return 1
}

function Invoke-DatabaseBackup {
    param(
        [PSCustomObject]$Config,
        [string]$ComposePath
    )

    if (-not (Test-DockerEngineResponding)) {
        Write-Host "[ERROR] Docker Engine is not running." -ForegroundColor Red
        return ""
    }

    $pgCid = Get-ContainerIdForService -ComposePath $ComposePath -Service "postgres"
    if ([string]::IsNullOrWhiteSpace($pgCid)) {
        Write-Host "[ERROR] PostgreSQL container is not created or running. Launch Agrimart first." -ForegroundColor Red
        return ""
    }

    $envSummary = Read-DotEnvSummary
    $backupRoot = Join-Path $script:RepoRoot ([string]$Config.backupDir)
    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null

    $ts = (Get-Date).ToString("yyyyMMdd_HHmmss")
    $dumpFile = Join-Path $backupRoot ("agrimart_{0}_{1}.dump" -f $envSummary.PostgresDb, $ts)
    $checksumFile = "${dumpFile}.sha256"
    $tmpInside = "/tmp/agrimart_backup_${ts}.dump"

    Write-Host "Creating verified PostgreSQL backup -> $dumpFile ..." -ForegroundColor Cyan
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $null = & docker exec $pgCid pg_dump -U $envSummary.PostgresUser -d $envSummary.PostgresDb -Fc -Z 9 -f $tmpInside 2>&1
    $dumpCode = $LASTEXITCODE
    if ($dumpCode -ne 0) {
        $ErrorActionPreference = $prev
        Write-Host "[ERROR] pg_dump failed (exit $dumpCode)." -ForegroundColor Red
        return ""
    }

    $null = & docker cp "${pgCid}:${tmpInside}" $dumpFile 2>&1
    $cpCode = $LASTEXITCODE
    $null = & docker exec $pgCid rm -f $tmpInside 2>&1
    $ErrorActionPreference = $prev

    if ($cpCode -ne 0 -or -not (Test-Path $dumpFile) -or (Get-Item $dumpFile).Length -le 0) {
        Write-Host "[ERROR] Backup verification failed: dump file missing or empty." -ForegroundColor Red
        return ""
    }

    $hash = (Get-FileHash -Path $dumpFile -Algorithm SHA256).Hash
    "$hash  $(Split-Path -Leaf $dumpFile)" | Out-File -FilePath $checksumFile -Encoding ascii

    Write-Host "Backup verified OK ($([math]::Round((Get-Item $dumpFile).Length / 1KB, 2)) KB, SHA-256: $hash)" -ForegroundColor Green
    Write-LauncherLog "Created PostgreSQL backup '$dumpFile' (SHA-256: $hash)."
    return $dumpFile
}

function Invoke-DatabaseRestore {
    param(
        [PSCustomObject]$Config,
        [string]$ComposePath,
        [string]$ExplicitBackupFile = "",
        [switch]$Confirmed
    )

    if (-not (Test-DockerEngineResponding)) {
        Write-Host "[ERROR] Docker Engine is not running." -ForegroundColor Red
        return 1
    }

    $pgCid = Get-ContainerIdForService -ComposePath $ComposePath -Service "postgres"
    if ([string]::IsNullOrWhiteSpace($pgCid)) {
        Write-Host "[ERROR] PostgreSQL container is not running. Launch Agrimart first." -ForegroundColor Red
        return 1
    }

    $backupRoot = Join-Path $script:RepoRoot ([string]$Config.backupDir)
    $selectedFile = $ExplicitBackupFile

    if ([string]::IsNullOrWhiteSpace($selectedFile)) {
        if (-not (Test-Path $backupRoot)) {
            Write-Host "[ERROR] No backups directory exists at: $backupRoot" -ForegroundColor Red
            return 1
        }
        $files = @(Get-ChildItem -Path $backupRoot -Filter "*.dump" | Sort-Object LastWriteTime -Descending)
        if ($files.Count -eq 0) {
            Write-Host "[ERROR] No .dump backups found in $backupRoot." -ForegroundColor Red
            return 1
        }
        Write-Host "Available database backups:" -ForegroundColor Cyan
        for ($i = 0; $i -lt $files.Count; $i++) {
            Write-Host ("  [{0}] {1} ({2} KB, {3})" -f ($i + 1), $files[$i].Name, [math]::Round($files[$i].Length / 1KB, 1), $files[$i].LastWriteTime)
        }
        $choice = Read-Host "Enter backup number to restore (or 0 to cancel)"
        if ($choice -eq "0" -or [string]::IsNullOrWhiteSpace($choice)) {
            Write-Host "Restore cancelled." -ForegroundColor Yellow
            return 0
        }
        $idx = 0
        if (-not [int]::TryParse($choice, [ref]$idx) -or $idx -lt 1 -or $idx -gt $files.Count) {
            Write-Host "[ERROR] Invalid selection." -ForegroundColor Red
            return 1
        }
        $selectedFile = $files[$idx - 1].FullName
    }

    if (-not (Test-Path $selectedFile) -or (Get-Item $selectedFile).Length -le 0) {
        Write-Host "[ERROR] Backup file not found or empty: $selectedFile" -ForegroundColor Red
        return 1
    }

    $checksumFile = "${selectedFile}.sha256"
    if (Test-Path $checksumFile) {
        $expected = ((Get-Content $checksumFile -TotalCount 1).Split(" ", [System.StringSplitOptions]::RemoveEmptyEntries))[0]
        $actual = (Get-FileHash -Path $selectedFile -Algorithm SHA256).Hash
        if ($expected.ToUpperInvariant() -ne $actual.ToUpperInvariant()) {
            Write-Host "[ERROR] SHA-256 checksum mismatch for $selectedFile. Aborting restore." -ForegroundColor Red
            return 1
        }
        Write-Host "Checksum verified OK ($actual)." -ForegroundColor Green
    }

    if (-not $Confirmed) {
        Write-Host ""
        Write-Host "WARNING: Restoring replaces ALL current tables and data in the active PostgreSQL database!" -ForegroundColor Yellow
        $typed = Read-Host "Type RESTORE to confirm"
        if ($typed -ne "RESTORE") {
            Write-Host "Restore aborted safely." -ForegroundColor Yellow
            return 0
        }
    }

    Write-Host "Taking pre-restore safety backup before modifying database..." -ForegroundColor Cyan
    $safetyDump = Invoke-DatabaseBackup -Config $Config -ComposePath $ComposePath
    if ([string]::IsNullOrWhiteSpace($safetyDump)) {
        Write-Host "[WARN] Pre-restore safety backup could not be created; aborting restore to protect data." -ForegroundColor Red
        return 1
    }

    $envSummary = Read-DotEnvSummary
    $tmpInside = "/tmp/agrimart_restore_input.dump"

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        Write-Host "Pausing backend service cleanly during database restore..." -ForegroundColor Cyan
        $null = & docker compose -f $ComposePath stop backend 2>&1

        $null = & docker cp $selectedFile "${pgCid}:${tmpInside}" 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to copy dump file into PostgreSQL container."
        }

        $listOut = & docker exec $pgCid pg_restore -l $tmpInside 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "Invalid PostgreSQL custom-format dump: $($listOut -join ' ')"
        }

        $restoreOut = & docker exec $pgCid pg_restore -U $envSummary.PostgresUser -d $envSummary.PostgresDb --clean --if-exists --no-owner --no-privileges $tmpInside 2>&1
        $restoreCode = $LASTEXITCODE
        $null = & docker exec $pgCid rm -f $tmpInside 2>&1
        if ($restoreCode -ne 0) {
            throw "pg_restore failed (exit $restoreCode): $($restoreOut -join ' ')"
        }

        Write-Host "Restarting backend and verifying connectivity..." -ForegroundColor Cyan
        $null = & docker compose -f $ComposePath start backend 2>&1
        $ErrorActionPreference = $prev
    } catch {
        Write-Host "[ERROR] Restore failed: $($_.Exception.Message)" -ForegroundColor Red
        Write-LauncherLog -Level "ERROR" -Message "Restore failed: $($_.Exception.Message)"
        return 1
    } finally {
        Pop-Location
    }

    $deadline = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $deadline) {
        $beReady = Invoke-LocalHttpProbe -Url $Config.backendReadyUrl
        if ($beReady.Ok) {
            Write-Host "Database restore complete and backend readiness verified (HTTP 200)." -ForegroundColor Green
            Write-LauncherLog "Database restored from '$selectedFile' cleanly."
            return 0
        }
        Start-Sleep -Seconds 2
    }

    Write-Host "[WARN] Restore finished, but backend readiness did not return 200 within 60s." -ForegroundColor Yellow
    return 1
}

function Get-GitVersionMetadata {
    param([PSCustomObject]$Config)

    $verFile = Join-Path $script:RepoRoot "VERSION"
    $version = if (Test-Path $verFile) { (Get-Content $verFile -TotalCount 1).Trim() } else { "0.1.0" }
    $lastUpdate = "Never recorded"
    if (Test-Path $script:UpdateStatePath) {
        try {
            $st = Get-Content $script:UpdateStatePath -Raw | ConvertFrom-Json
            if ($st.lastSuccessfulUpdate) { $lastUpdate = $st.lastSuccessfulUpdate }
        } catch {}
    }

    $hasGit = ($null -ne (Get-Command git -ErrorAction SilentlyContinue)) -and (Test-Path (Join-Path $script:RepoRoot ".git"))
    if (-not $hasGit) {
        return [PSCustomObject]@{
            Version      = $version
            Branch       = "Unknown (Git metadata unavailable)"
            Commit       = "Unknown"
            CommitDate   = "Unknown"
            RemoteName   = $Config.trustedGitRemote
            RemoteUrl    = ""
            DirtyFiles   = @()
            LastUpdated  = $lastUpdate
            HasGit       = $false
        }
    }

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $branch = (& git rev-parse --abbrev-ref HEAD 2>$null | Out-String).Trim()
        $commit = (& git rev-parse --short HEAD 2>$null | Out-String).Trim()
        $commitDate = (& git log -1 --format=%ci 2>$null | Out-String).Trim()
        $remoteUrl = (& git remote get-url $Config.trustedGitRemote 2>$null | Out-String).Trim()
        $dirtyRaw = @(& git status --porcelain 2>$null)
        $ErrorActionPreference = $prev

        return [PSCustomObject]@{
            Version      = $version
            Branch       = $branch
            Commit       = $commit
            CommitDate   = $commitDate
            RemoteName   = $Config.trustedGitRemote
            RemoteUrl    = $remoteUrl
            DirtyFiles   = @($dirtyRaw | Where-Object { -not [string]::IsNullOrWhiteSpace("$_") })
            LastUpdated  = $lastUpdate
            HasGit       = $true
        }
    } finally {
        Pop-Location
    }
}

function Invoke-UpdateAgrimart {
    param(
        [PSCustomObject]$Config,
        [string]$ComposePath,
        [switch]$ForceNonInteractive
    )

    $meta = Get-GitVersionMetadata -Config $Config
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "        AGRIMART UPDATE & VERSION" -ForegroundColor White
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host ("Installed Version  : {0}" -f $meta.Version)
    Write-Host ("Current Branch     : {0}" -f $meta.Branch)
    Write-Host ("Current Commit     : {0} ({1})" -f $meta.Commit, $meta.CommitDate)
    Write-Host ("Update Source      : {0}" -f $(if ($meta.RemoteUrl) { "$($meta.RemoteName) -> $($meta.RemoteUrl)" } else { "Not configured" }))
    Write-Host ("Last Update Run    : {0}" -f $meta.LastUpdated)
    Write-Host ("Working Tree       : {0}" -f $(if ($meta.DirtyFiles.Count -eq 0) { "Clean" } else { "$($meta.DirtyFiles.Count) modified/untracked path(s)" }))
    Write-Host "========================================" -ForegroundColor Cyan

    if ($meta.DirtyFiles.Count -gt 0) {
        Write-Host ""
        Write-Host "[WARN] Uncommitted modifications or untracked files detected in the working tree:" -ForegroundColor Yellow
        $meta.DirtyFiles | Select-Object -First 20 | ForEach-Object { Write-Host "  $_" -ForegroundColor Yellow }
        if (-not [string]::IsNullOrWhiteSpace($meta.RemoteUrl)) {
            Write-Host ""
            Write-Host "[STOPPED] Please commit, stash, or manually back up your local changes before pulling remote updates." -ForegroundColor Cyan
            Write-Host "Agrimart will NEVER run 'git reset --hard' or discard your files." -ForegroundColor Green
            return 1
        }
        Write-Host "No remote updates will be pulled; local files are preserved untouched." -ForegroundColor Cyan
    }

    if ([string]::IsNullOrWhiteSpace($meta.RemoteUrl)) {
        Write-Host ""
        Write-Host "Automatic remote Git updates are NOT configured (no remote named '$($meta.RemoteName)')." -ForegroundColor Yellow
        Write-Host "To configure a trusted update source later, run:" -ForegroundColor Cyan
        Write-Host "  git remote add $($meta.RemoteName) <your-trusted-repository-url>" -ForegroundColor White
        Write-Host ""
        if (-not $ForceNonInteractive -and -not $NonInteractive) {
            $ans = Read-Host "Run a safe LOCAL Docker image rebuild + database migration instead? [y/N]"
            if ($ans.Trim().ToLowerInvariant() -ne "y") {
                Write-Host "Local update cancelled." -ForegroundColor Yellow
                return 0
            }
        }
        $pgCid = Get-ContainerIdForService -ComposePath $ComposePath -Service "postgres"
        if (-not [string]::IsNullOrWhiteSpace($pgCid)) {
            $bkp = Invoke-DatabaseBackup -Config $Config -ComposePath $ComposePath
            if ([string]::IsNullOrWhiteSpace($bkp)) {
                Write-Host "[ERROR] Pre-update backup failed; aborting rebuild." -ForegroundColor Red
                return 1
            }
        }
        $rc = Invoke-LaunchAgrimart -Config $Config -ComposePath $ComposePath -Rebuild -NoBrowserPrompt
        if ($rc -eq 0) {
            New-Item -ItemType Directory -Force -Path $script:LogDir | Out-Null
            @{ lastSuccessfulUpdate = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss"); mode = "local-rebuild"; commit = $meta.Commit } | ConvertTo-Json | Out-File -FilePath $script:UpdateStatePath -Encoding UTF8
        }
        return $rc
    }

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        Write-Host "Checking '$($meta.RemoteName)' for updates..." -ForegroundColor Cyan
        $fetchOut = & git fetch $meta.RemoteName 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[ERROR] git fetch failed: $($fetchOut -join "`n")" -ForegroundColor Red
            return 1
        }
        $incoming = @(& git log "HEAD..$($meta.RemoteName)/$($meta.Branch)" --oneline 2>$null | Where-Object { -not [string]::IsNullOrWhiteSpace("$_") })
        $ErrorActionPreference = $prev

        if (@($incoming).Count -eq 0) {
            Write-Host "Code is already up to date with $($meta.RemoteName)/$($meta.Branch)." -ForegroundColor Green
            return 0
        }

        Write-Host "Available commits to apply ($(@($incoming).Count)):" -ForegroundColor Cyan
        $incoming | ForEach-Object { Write-Host "  $_" }

        if (-not $ForceNonInteractive -and -not $NonInteractive) {
            $confirm = Read-Host "Back up PostgreSQL, apply update cleanly (--ff-only), rebuild, and migrate? [y/N]"
            if ($confirm.Trim().ToLowerInvariant() -ne "y") {
                Write-Host "Update cancelled." -ForegroundColor Yellow
                return 0
            }
        }

        $pgCid = Get-ContainerIdForService -ComposePath $ComposePath -Service "postgres"
        if (-not [string]::IsNullOrWhiteSpace($pgCid)) {
            $bkp = Invoke-DatabaseBackup -Config $Config -ComposePath $ComposePath
            if ([string]::IsNullOrWhiteSpace($bkp)) {
                Write-Host "[ERROR] Pre-update backup failed; aborting update." -ForegroundColor Red
                return 1
            }
        }

        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $pullOut = & git pull --ff-only $meta.RemoteName $meta.Branch 2>&1
        $pullCode = $LASTEXITCODE
        $ErrorActionPreference = $prev
        if ($pullCode -ne 0) {
            Write-Host "[ERROR] Fast-forward pull failed safely without overwriting local history: $($pullOut -join "`n")" -ForegroundColor Red
            return 1
        }
    } finally {
        Pop-Location
    }

    $launchCode = Invoke-LaunchAgrimart -Config $Config -ComposePath $ComposePath -Rebuild -NoBrowserPrompt
    if ($launchCode -eq 0) {
        $newMeta = Get-GitVersionMetadata -Config $Config
        New-Item -ItemType Directory -Force -Path $script:LogDir | Out-Null
        @{ lastSuccessfulUpdate = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss"); mode = "git-ff-only"; commit = $newMeta.Commit } | ConvertTo-Json | Out-File -FilePath $script:UpdateStatePath -Encoding UTF8
    }
    return $launchCode
}

function Invoke-ViewLogs {
    param(
        [PSCustomObject]$Config,
        [string]$ComposePath,
        [string]$Service = "all",
        [int]$Tail = 100,
        [switch]$Follow
    )

    if (-not (Test-DockerEngineResponding)) {
        Write-Host "[ERROR] Docker Engine is not running." -ForegroundColor Red
        return 1
    }

    $svcArgs = @("compose", "-f", $ComposePath, "logs", "--no-color", "--tail", "$Tail")
    if ($Follow) { $svcArgs += "-f" }
    if ($Service -ne "all") { $svcArgs += $Service }

    Push-Location $script:RepoRoot
    try {
        $prev = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & docker @svcArgs 2>&1 | ForEach-Object {
            Write-Host (Remove-SensitiveLogText -Text "$_")
        }
        $code = $LASTEXITCODE
        $ErrorActionPreference = $prev
        return $code
    } finally {
        Pop-Location
    }
}

function Invoke-SingleAction {
    param(
        [string]$RequestedAction,
        [PSCustomObject]$Config,
        [string]$ComposePath
    )

    switch ($RequestedAction) {
        "Launch" {
            return (Invoke-LaunchAgrimart -Config $Config -ComposePath $ComposePath -Rebuild:$RebuildImages -NoBrowserPrompt:$NoBrowser)
        }
        "Stop" {
            return (Invoke-StopAgrimart -ComposePath $ComposePath)
        }
        "Restart" {
            return (Invoke-RestartAgrimart -Config $Config -ComposePath $ComposePath)
        }
        "Status" {
            Show-ApplicationStatus -Config $Config -ComposePath $ComposePath
            return 0
        }
        "Update" {
            return (Invoke-UpdateAgrimart -Config $Config -ComposePath $ComposePath -ForceNonInteractive:$NonInteractive)
        }
        "Logs" {
            return (Invoke-ViewLogs -Config $Config -ComposePath $ComposePath -Service $LogService -Tail $LogTail -Follow:$FollowLogs)
        }
        "Backup" {
            $bkp = Invoke-DatabaseBackup -Config $Config -ComposePath $ComposePath
            if ([string]::IsNullOrWhiteSpace($bkp)) { return 1 }
            return 0
        }
        "Restore" {
            return (Invoke-DatabaseRestore -Config $Config -ComposePath $ComposePath -ExplicitBackupFile $BackupFile -Confirmed:$ConfirmRestore)
        }
        "OpenWeb" {
            Write-Host "Opening $($Config.frontendUrl) ..." -ForegroundColor Cyan
            Start-Process $Config.frontendUrl | Out-Null
            return 0
        }
        "OpenDocs" {
            $envSummary = Read-DotEnvSummary
            if ($envSummary.AppEnv -notin @("development", "test")) {
                Write-Host "[ERROR] API Documentation is disabled in '$($envSummary.AppEnv)' mode." -ForegroundColor Yellow
                return 1
            }
            Write-Host "Opening $($Config.backendDocsUrl) ..." -ForegroundColor Cyan
            Start-Process $Config.backendDocsUrl | Out-Null
            return 0
        }
        "Shortcut" {
            $scScript = Join-Path $script:LauncherDir "Create-Desktop-Shortcut.ps1"
            if (-not (Test-Path $scScript)) {
                Write-Host "[ERROR] Shortcut helper not found: $scScript" -ForegroundColor Red
                return 1
            }
            if ($RemoveShortcut) {
                & $scScript -Remove -ShortcutName $Config.shortcutName
            } else {
                & $scScript -ShortcutName $Config.shortcutName
            }
            return 0
        }
        default {
            return 1
        }
    }
}

if (-not $DotSourceOnly) {
    $config = Load-LauncherConfig
    $resolvedCompose = Get-ResolveComposePath -Config $config -OverridePath $ComposeFile

    if (-not [string]::IsNullOrWhiteSpace($Action)) {
        $exitCode = Invoke-SingleAction -RequestedAction $Action -Config $config -ComposePath $resolvedCompose
        exit $exitCode
    }

    while ($true) {
        $envSummary = Read-DotEnvSummary
        $docsEnabled = ($envSummary.AppEnv -in @("development", "test"))
        Write-Host ""
        Write-Host "========================================" -ForegroundColor Green
        Write-Host "             AGRIMART" -ForegroundColor White
        Write-Host "       Agricultural Marketplace" -ForegroundColor Yellow
        Write-Host "========================================" -ForegroundColor Green
        Write-Host "  1. Launch Agrimart"
        Write-Host "  2. Stop Agrimart"
        Write-Host "  3. Restart Agrimart"
        Write-Host "  4. Check Application Status"
        Write-Host "  5. Update Agrimart"
        Write-Host "  6. View Application Logs"
        Write-Host "  7. Backup Database"
        Write-Host "  8. Restore Database"
        Write-Host "  9. Open Website ($($config.frontendUrl))"
        if ($docsEnabled) {
            Write-Host " 10. Open API Documentation (development only)"
        }
        Write-Host " 11. Create or Remove Desktop Shortcut"
        Write-Host "  0. Exit"
        Write-Host "========================================" -ForegroundColor Green
        $choice = (Read-Host "Select an option").Trim()

        switch ($choice) {
            "1"  { $null = Invoke-SingleAction -RequestedAction "Launch" -Config $config -ComposePath $resolvedCompose }
            "2"  { $null = Invoke-SingleAction -RequestedAction "Stop" -Config $config -ComposePath $resolvedCompose }
            "3"  { $null = Invoke-SingleAction -RequestedAction "Restart" -Config $config -ComposePath $resolvedCompose }
            "4"  { $null = Invoke-SingleAction -RequestedAction "Status" -Config $config -ComposePath $resolvedCompose }
            "5"  { $null = Invoke-SingleAction -RequestedAction "Update" -Config $config -ComposePath $resolvedCompose }
            "6"  {
                Write-Host "Logs Service: [1] All  [2] Backend  [3] Frontend  [4] PostgreSQL  [5] Redis"
                $svcChoice = (Read-Host "Choose service (default 1)").Trim()
                $svcMap = @{ "1" = "all"; "2" = "backend"; "3" = "frontend"; "4" = "postgres"; "5" = "redis" }
                $targetSvc = if ($svcMap.ContainsKey($svcChoice)) { $svcMap[$svcChoice] } else { "all" }
                $followAns = (Read-Host "Follow live logs (Ctrl+C to stop)? [y/N]").Trim().ToLowerInvariant()
                $null = Invoke-ViewLogs -Config $config -ComposePath $resolvedCompose -Service $targetSvc -Tail ([int]$config.logTailLines) -Follow:($followAns -eq "y")
            }
            "7"  { $null = Invoke-SingleAction -RequestedAction "Backup" -Config $config -ComposePath $resolvedCompose }
            "8"  { $null = Invoke-SingleAction -RequestedAction "Restore" -Config $config -ComposePath $resolvedCompose }
            "9"  { $null = Invoke-SingleAction -RequestedAction "OpenWeb" -Config $config -ComposePath $resolvedCompose }
            "10" {
                if ($docsEnabled) {
                    $null = Invoke-SingleAction -RequestedAction "OpenDocs" -Config $config -ComposePath $resolvedCompose
                } else {
                    Write-Host "Invalid option." -ForegroundColor Yellow
                }
            }
            "11" {
                $scAns = (Read-Host "Enter [C] to create shortcut or [R] to remove shortcut").Trim().ToLowerInvariant()
                $scScript = Join-Path $script:LauncherDir "Create-Desktop-Shortcut.ps1"
                if ($scAns -eq "r") { & $scScript -Remove -ShortcutName $config.shortcutName }
                else { & $scScript -ShortcutName $config.shortcutName }
            }
            "0"  {
                Write-Host "Goodbye from Agrimart Launcher." -ForegroundColor Green
                exit 0
            }
            default {
                Write-Host "Please select a valid menu option." -ForegroundColor Yellow
            }
        }
    }
}
