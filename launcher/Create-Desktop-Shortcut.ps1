param(
    [switch]$Remove,
    [string]$ShortcutName = "Agrimart"
)

$ErrorActionPreference = "Stop"

$launcherDir = $PSScriptRoot
$batPath = Join-Path $launcherDir "Agrimart.bat"
$desktopDir = [Environment]::GetFolderPath("Desktop")
if ([string]::IsNullOrWhiteSpace($desktopDir)) {
    throw "Unable to locate the Windows Desktop folder."
}

$shortcutPath = Join-Path $desktopDir ("{0}.lnk" -f $ShortcutName)

if ($Remove) {
    if (Test-Path $shortcutPath) {
        Remove-Item -Path $shortcutPath -Force
        Write-Output "Removed desktop shortcut: $shortcutPath"
    } else {
        Write-Output "Desktop shortcut does not exist: $shortcutPath"
    }
    exit 0
}

if (-not (Test-Path $batPath)) {
    throw "Agrimart.bat not found at: $batPath"
}

$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $batPath
$shortcut.WorkingDirectory = $launcherDir
$shortcut.Description = "Launch and manage Agrimart Agricultural Marketplace"
$shortcut.IconLocation = "%SystemRoot%\System32\SHELL32.dll,14"
$shortcut.Save()

Write-Output "Desktop shortcut created: $shortcutPath -> $batPath"
