param(
    [string]$ContainerName = "agrimart-postgres",
    [string]$DbUser = "mandimitra",
    [string]$DbName = "mandimitra",
    [string]$OutputDir = "backups"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$dumpFile = Join-Path $OutputDir "agrimart_${DbName}_${timestamp}.dump"
$checksumFile = "${dumpFile}.sha256"

# Pass PGPASSWORD cleanly inside container environment without exposing it in CLI args or logs.
if ($env:PGPASSWORD) {
    $envArgs = @("-e", "PGPASSWORD=$($env:PGPASSWORD)")
} else {
    $envArgs = @()
}

$tmpInside = "/tmp/agrimart_backup_${timestamp}.dump"
& docker exec @envArgs $ContainerName pg_dump -U $DbUser -d $DbName -Fc -Z 9 -f $tmpInside
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed with exit code $LASTEXITCODE"
}

& docker cp "${ContainerName}:${tmpInside}" $dumpFile
if ($LASTEXITCODE -ne 0) {
    throw "Failed to copy backup dump from container"
}

& docker exec $ContainerName rm -f $tmpInside | Out-Null

$hash = (Get-FileHash -Path $dumpFile -Algorithm SHA256).Hash
"$hash  $(Split-Path -Leaf $dumpFile)" | Out-File -FilePath $checksumFile -Encoding ascii

Write-Output "Backup created cleanly: $dumpFile"
Write-Output "SHA-256 checksum saved: $checksumFile ($hash)"
