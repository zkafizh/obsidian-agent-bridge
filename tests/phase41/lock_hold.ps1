#requires -Version 5.1
param(
    [Parameter(Mandatory)][string]$Common,
    [Parameter(Mandatory)][string]$LockDir,
    [Parameter(Mandatory)][string]$Marker,
    [int]$HoldSeconds = 4
)

# Fixture-only lock holder: proves mutual exclusion deterministically.
# Name must match the canonical vault-scoped lock used by install/uninstall/
# backup (Phase 4.2 / C1).
. $Common
$lock = Acquire-OabLock $LockDir 'oab'
try {
    [IO.File]::WriteAllText($Marker, 'held')
    Start-Sleep -Seconds $HoldSeconds
}
finally { Release-OabLock $lock }
