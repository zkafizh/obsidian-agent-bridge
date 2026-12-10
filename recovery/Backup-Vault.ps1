#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$VaultRoot,
    [Parameter(Mandatory)][string]$BackupRoot,
    [Parameter(Mandatory)][string]$AgentHome,
    [Parameter(Mandatory)][ValidateSet('OMP', 'DSH')][string]$Agent,
    [string]$SnapshotId = ('oab-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')),
    [switch]$Apply,
    [switch]$ConfirmQuiescent,
    [Alias('FixtureMode')][switch]$AllowAgentProcesses
)

# Portable configuration backup (Phase 3 default scope):
# - fingerprints ONLY for credential-adjacent config (bytes are never copied);
# - registries (skills/MCP manifests) and the vault files are copied;
# - native session stores and SQLite databases are excluded by design.
# Preview is strictly read-only (no lock, no directories, no recovery).
# -Apply requires -ConfirmQuiescent and refuses while an agent runs, unless
# the explicitly fixture-named -FixtureMode override is passed by a test.

. (Join-Path $PSScriptRoot 'Recovery.Common.ps1')
Assert-OabId $SnapshotId
Assert-OabRawRoot $VaultRoot 'VaultRoot'
Assert-OabRawRoot $BackupRoot 'BackupRoot'
Assert-OabRawRoot $AgentHome 'AgentHome'
$VaultRoot = [IO.Path]::GetFullPath($VaultRoot)
$BackupRoot = [IO.Path]::GetFullPath($BackupRoot)
$AgentHome = [IO.Path]::GetFullPath($AgentHome)
$journalWork = Join-OabPath $BackupRoot 'journal-work'

$plan = [Collections.Generic.List[object]]::new()
$blockers = [Collections.Generic.List[string]]::new()
$fingerprints = [Collections.Generic.List[object]]::new()

function Add-Copy([string]$FromAbs, [string]$To) {
    if ($null -eq (Get-OabAttributes $FromAbs)) { $blockers.Add("Missing input: $To"); return }
    if (Test-OabExcludedName ([IO.Path]::GetFileName($FromAbs))) { $blockers.Add("Excluded credential-shaped input: $To"); return }
    if (Test-OabSqliteName ([IO.Path]::GetFileName($FromAbs))) { $blockers.Add("SQLite in default scope (excluded): $To"); return }
    $plan.Add([pscustomobject]@{ From = $FromAbs; Path = $To; Bytes = [IO.FileInfo]::new($FromAbs).Length })
}

function Add-Fingerprint([string]$RelPath) {
    $file = Join-OabPath $AgentHome $RelPath
    if ($null -eq (Get-OabAttributes $file)) { return }
    $fp = Get-OabFingerprint $file
    $fingerprints.Add([pscustomobject]@{ Path = $RelPath; Bytes = $fp.Bytes; SHA256 = $fp.SHA256 })
}

foreach ($rel in @('AGENTS.md', 'Memory/Index.md', 'Memory/Preferences.md',
                   'Workflows/Agent-Handover.md', 'Sessions/README.md',
                   'Shared-Skills/manifest.json', 'MCP-Servers/manifest.json',
                   'Plugin-Registry/OMP.json', 'Plugin-Registry/DSH.json')) {
    $candidate = Get-OabContained $VaultRoot $rel 'Backup vault input'
    if ($null -ne (Get-OabAttributes $candidate)) { Add-Copy $candidate ('vault/' + $rel) }
}
if ($Agent -eq 'OMP') {
    foreach ($rel in @('agent/mcp.json', 'agent/config.yml', 'agent/lsp.json', 'agent/models.yml')) { Add-Fingerprint $rel }
}
else {
    foreach ($profile in @('desktop', 'web')) {
        foreach ($rel in @('package.json', 'cordis.yml', 'cordis.patch.yml')) {
            Add-Fingerprint ('profiles/' + $profile + '/' + $rel)
        }
    }
}
foreach ($entry in @($plan)) {
    try { Assert-OabReadable $entry.From } catch { $blockers.Add("Locked input: $($entry.Path)") }
}

$result = [ordered]@{
    Mode = 'Preview'; Agent = $Agent; SnapshotId = $SnapshotId
    CopyFiles = @($plan).Count
    CopyBytes = [long](($plan | Measure-Object Bytes -Sum).Sum)
    ConfigurationFingerprints = @($fingerprints).Count
    Blockers = @($blockers.ToArray())
    Writes = 0
}
if (-not $Apply) { [pscustomobject]$result; return }

if (-not $ConfirmQuiescent) { throw '-Apply requires -ConfirmQuiescent (operator confirms agents are closed).' }
if (@(Get-OabAgentProcesses).Count -and -not $AllowAgentProcesses) {
    throw 'An agent process is running; close it before backup (fail-closed). -FixtureMode exists only for isolated fixtures.'
}
if ($blockers.Count) { throw ('Backup blocked: ' + ($blockers -join '; ')) }

$lock = $null
$vaultLock = $null
try {
    # Canonical vault lock first (prevents torn snapshots vs install/uninstall),
    # then the per-root lock. Order is fixed: vault -> root.
    $vaultLock = Acquire-OabVaultLock $VaultRoot
    $lock = Acquire-OabLock $BackupRoot 'backup'
    foreach ($journalDir in @(Get-ChildItem -LiteralPath $journalWork -Directory -Filter 'journal-*' -ErrorAction SilentlyContinue)) {
        $note = Invoke-OabRecovery $journalDir.FullName $BackupRoot $journalWork
        if ($note -ne 'clean') { Write-Warning ('Recovered interrupted replace: ' + $note) }
    }
    $stage = New-OabStage $BackupRoot $SnapshotId
    try {
        $entries = foreach ($item in @($plan)) {
            $to = Get-OabContained $stage.Partial $item.Path 'Snapshot payload'
            $fp = Copy-VerifiedOabFile $item.From $to
            [pscustomobject]@{ Path = $item.Path; Bytes = $fp.Bytes; SHA256 = $fp.SHA256 }
        }
        foreach ($fp in @($fingerprints)) {
            $file = Join-OabPath $AgentHome $fp.Path
            $now = Get-OabFingerprint $file
            if ($now.SHA256 -ne $fp.SHA256 -or $now.Bytes -ne $fp.Bytes) {
                throw 'Configuration changed during backup; snapshot not published.'
            }
        }
        Write-NewOabJson (Join-OabPath $stage.Partial 'snapshot.json') ([ordered]@{
            SchemaVersion = 1; SnapshotId = $SnapshotId; Agent = $Agent
            CreatedUtc = [DateTime]::UtcNow.ToString('o')
            ConfigurationFingerprints = @($fingerprints.ToArray())
            Files = @($entries)
        })
        [IO.Directory]::Move($stage.Partial, $stage.Target)
        $result.Mode = 'VerifiedSnapshot'
        $result.Writes = @($entries).Count
        [pscustomobject]$result
    }
    catch {
        if (Test-Path -LiteralPath $stage.Partial) { Remove-Item -LiteralPath $stage.Partial -Recurse -Force }
        throw
    }
}
finally { Release-OabLock $lock; Release-OabLock $vaultLock }
