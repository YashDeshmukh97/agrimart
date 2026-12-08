param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,
    [string]$TargetDb = "mandimitra_restore_verify",
    [string]$ContainerName = "agrimart-postgres",
    [string]$DbUser = "mandimitra",
    [switch]$DropTargetIfExists
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}

$checksumFile = "${BackupFile}.sha256"
if (Test-Path $checksumFile) {
    $expected = ((Get-Content $checksumFile -TotalCount 1).Split(" ", [System.StringSplitOptions]::RemoveEmptyEntries))[0]
    $actual = (Get-FileHash -Path $BackupFile -Algorithm SHA256).Hash
    if ($expected.ToUpperInvariant() -ne $actual.ToUpperInvariant()) {
        throw "Checksum verification failed for $BackupFile"
    }
    Write-Output "Checksum verified OK: $actual"
}

$envArgs = if ($env:PGPASSWORD) { @("-e", "PGPASSWORD=$($env:PGPASSWORD)") } else { @() }

if ($DropTargetIfExists) {
    & docker exec @envArgs $ContainerName psql -U $DbUser -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ${TargetDb};" | Out-Null
}
& docker exec @envArgs $ContainerName psql -U $DbUser -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE ${TargetDb};" | Out-Null

$tmpInside = "/tmp/agrimart_restore_input.dump"
& docker cp $BackupFile "${ContainerName}:${tmpInside}"
if ($LASTEXITCODE -ne 0) {
    throw "Failed to copy backup dump into container"
}

try {
    & docker exec @envArgs $ContainerName pg_restore -U $DbUser -d $TargetDb --clean --if-exists --no-owner --no-privileges $tmpInside
    if ($LASTEXITCODE -ne 0) {
        throw "pg_restore exited with code $LASTEXITCODE"
    }
} finally {
    & docker exec $ContainerName rm -f $tmpInside | Out-Null
}

Write-Output "Restore completed cleanly into target database: $TargetDb"
