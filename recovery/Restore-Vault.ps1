#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$BackupRoot,
    [Parameter(Mandatory)][string]$SnapshotId,
    [Parameter(Mandatory)][string]$StageRoot,
    [Parameter(Mandatory)][string]$RestoreId,
    [switch]$Apply
)

# Restore publishes an isolated, verified STAGE only: it never writes to a
# vault or agent home. Preview is strictly read-only (no lock, no recovery,
# no directories). Snapshot metadata paths are validated relative to the
# snapshot root; hashes only select/verify payloads, never authorize paths.

. (Join-Path $PSScriptRoot 'Recovery.Common.ps1')
Assert-OabId $SnapshotId
Assert-OabId $RestoreId
Assert-OabRawRoot $BackupRoot 'BackupRoot'
Assert-OabRawRoot $StageRoot 'StageRoot'
$BackupRoot = [IO.Path]::GetFullPath($BackupRoot)
$StageRoot = [IO.Path]::GetFullPath($StageRoot)
$journalWork = Join-OabPath $StageRoot 'journal-work'

function Get-VerifiedSnapshot([string]$Root, [string]$Id) {
    $snapshotRoot = Get-OabContained $Root $Id 'Snapshot directory'
    $attrs = Get-OabAttributes $snapshotRoot
    if ($null -eq $attrs -or -not ($attrs -band [IO.FileAttributes]::Directory)) {
        throw 'Snapshot directory is missing.'
    }
    $manifest = Read-OabJson (Get-OabContained $snapshotRoot 'snapshot.json' 'Snapshot manifest')
    if ($manifest.SchemaVersion -ne 1 -or $manifest.SnapshotId -ne $Id -or $manifest.Files -isnot [array]) {
        throw 'Unexpected snapshot schema or identity.'
    }
    $seen = @{}
    foreach ($entry in @($manifest.Files)) {
        if ($null -eq $entry.PSObject.Properties['Path'] -or $null -eq $entry.PSObject.Properties['SHA256'] -or
            $null -eq $entry.PSObject.Properties['Bytes']) { throw 'Invalid snapshot manifest entry.' }
        $path = Get-OabContained $snapshotRoot $entry.Path 'Snapshot payload'
        if ($entry.SHA256 -notmatch '\A[0-9a-fA-F]{64}\z' -or $entry.Bytes -lt 0) {
            throw 'Invalid snapshot manifest entry.'
        }
        if ($seen.ContainsKey($entry.Path)) { throw 'Duplicate snapshot manifest entry.' }
        if ($null -eq (Get-OabAttributes $path)) { throw 'Snapshot payload missing.' }
        $fp = Get-OabFingerprint $path
        if ($fp.Bytes -ne $entry.Bytes -or $fp.SHA256 -ne $entry.SHA256) { throw 'Snapshot payload hash or length mismatch.' }
        $seen[$entry.Path] = $true
    }
    if (-not $seen.Count) { throw 'Snapshot is empty.' }
    [pscustomobject]@{ Root = $snapshotRoot; Manifest = $manifest }
}

$snapshot = Get-VerifiedSnapshot $BackupRoot $SnapshotId
$outcome = [ordered]@{
    Mode = 'Preview'; Snapshot = $SnapshotId; RestoreId = $RestoreId
    Files = @($snapshot.Manifest.Files).Count
    Destination = (Get-OabContained $StageRoot $RestoreId 'Restore stage')
    LiveStateWritten = $false; Writes = 0
}
if (-not $Apply) { [pscustomobject]$outcome; return }

$lock = $null
try {
    $lock = Acquire-OabLock $StageRoot 'restore'
    foreach ($journalDir in @(Get-ChildItem -LiteralPath $journalWork -Directory -Filter 'journal-*' -ErrorAction SilentlyContinue)) {
        $note = Invoke-OabRecovery $journalDir.FullName $StageRoot $journalWork
        if ($note -ne 'clean') { Write-Warning ('Recovered interrupted replace: ' + $note) }
    }
    $snapshot = Get-VerifiedSnapshot $BackupRoot $SnapshotId
    $stage = New-OabStage $StageRoot $RestoreId
    try {
        foreach ($entry in @($snapshot.Manifest.Files)) {
            $from = Get-OabContained $snapshot.Root $entry.Path 'Snapshot payload'
            $to = Get-OabContained $stage.Partial $entry.Path 'Restore target'
            $actual = Copy-VerifiedOabFile $from $to
            if ($actual.Bytes -ne $entry.Bytes -or $actual.SHA256 -ne $entry.SHA256) {
                throw 'Snapshot changed during staging.'
            }
        }
        Write-NewOabJson (Get-OabContained $stage.Partial 'restore-plan.json' 'Restore plan') ([ordered]@{
            Snapshot = $SnapshotId; RestoreId = $RestoreId
            Files = @($snapshot.Manifest.Files).Count
            RequiresExplicitCutover = $true
        })
        [IO.Directory]::Move($stage.Partial, $stage.Target)
        $outcome.Mode = 'IsolatedStage'
        $outcome.Writes = @($snapshot.Manifest.Files).Count
        [pscustomobject]$outcome
    }
    catch {
        if (Test-Path -LiteralPath $stage.Partial) { Remove-Item -LiteralPath $stage.Partial -Recurse -Force }
        throw
    }
}
finally { Release-OabLock $lock }
