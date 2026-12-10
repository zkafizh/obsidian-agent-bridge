#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$RepoRoot,
    [Parameter(Mandatory)][string]$VaultRoot,
    [ValidateSet('OMP', 'DSH', 'Both')][string]$Mode = 'Both',
    [string]$SkillsRoot,
    [string]$OmpHome,
    [string]$DshHome,
    [string]$BackupRoot,
    [switch]$Apply,
    [switch]$FixtureMode,
    [string]$FixtureFailAfterStep = ''
)

# Portable installer (Phase 3/4.1). Preview is strictly read-only: it writes
# nothing, creates no lock, and runs no recovery. -Apply acquires the lock,
# recovers an interrupted transaction, performs journaled replacements,
# preserves any previous ownership manifest, and rolls back its own changes
# only on failure.

. (Join-Path $PSScriptRoot '..\recovery\Recovery.Common.ps1')
Assert-OabRawRoot $RepoRoot 'RepoRoot'
Assert-OabRawRoot $VaultRoot 'VaultRoot'
if ($SkillsRoot) { Assert-OabRawRoot $SkillsRoot 'SkillsRoot' }
if ($OmpHome) { Assert-OabRawRoot $OmpHome 'OmpHome' }
if ($DshHome) { Assert-OabRawRoot $DshHome 'DshHome' }
if ($BackupRoot) { Assert-OabRawRoot $BackupRoot 'BackupRoot' }
$RepoRoot = [IO.Path]::GetFullPath($RepoRoot)
$VaultRoot = [IO.Path]::GetFullPath($VaultRoot)
if ($SkillsRoot) { $SkillsRoot = [IO.Path]::GetFullPath($SkillsRoot) }
if ($OmpHome) { $OmpHome = [IO.Path]::GetFullPath($OmpHome) }
if ($DshHome) { $DshHome = [IO.Path]::GetFullPath($DshHome) }
if (-not $BackupRoot) { $BackupRoot = Join-OabPath $VaultRoot '.oab-backup' } else { $BackupRoot = [IO.Path]::GetFullPath($BackupRoot) }
# Read-only containment validation before any lock/directory creation:
# a junction/symlink anywhere in these roots must fail the command.
$null = Get-OabAttributes $VaultRoot
$null = Get-OabAttributes $RepoRoot

$templateRoot = Join-OabPath $RepoRoot 'vault-template'
$journalWork = Join-OabPath $BackupRoot 'journal-work'
$steps = [Collections.Generic.List[object]]::new()
$applied = [Collections.Generic.List[object]]::new()
$backups = [Collections.Generic.List[object]]::new()

function Add-Step([string]$Action, [string]$Path, [string]$Detail) {
    $steps.Add([pscustomobject]@{ Action = $Action; Path = $Path; Detail = $Detail })
}

function Backup-Existing([string]$AbsPath, [string]$RelKey) {
    if ($null -eq (Get-OabAttributes $AbsPath)) { return $null }
    [void][IO.Directory]::CreateDirectory($BackupRoot)
    $dest = Get-OabContained $BackupRoot ('install-backup/' + ($RelKey -replace '[^A-Za-z0-9._-]', '_')) 'Install backup'
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest))
    $null = Copy-VerifiedOabFile $AbsPath $dest
    $backups.Add([pscustomobject]@{
        Path = (Get-OabRelativePath $VaultRoot $AbsPath)
        BackupPath = (Get-OabRelativePath $VaultRoot $dest)
    })
    $dest
}

function Invoke-Rollback {
    $undone = 0
    foreach ($item in @($applied)) {
        try {
            if ($item.Action -eq 'CreateFile') {
                if ($null -ne (Get-OabAttributes $item.Path)) { [IO.File]::Delete($item.Path); $undone++ }
            }
            elseif ($item.Action -eq 'ReplaceFile' -and $item.BackupPath) {
                $null = Replace-OabFileTransactional $item.BackupPath $item.Path $VaultRoot $journalWork
                $undone++
            }
        }
        catch { Write-Warning ('Rollback step failed: ' + $_.Exception.Message) }
    }
    if ($script:ownershipExisted -and $script:ownershipBackupPath) {
        try {
            $null = Copy-VerifiedOabFile $script:ownershipBackupPath (Join-OabPath $VaultRoot '.oab/ownership.json')
            $undone++
        }
        catch { Write-Warning ('Ownership manifest restore failed: ' + $_.Exception.Message) }
    }
    $undone
}

function Install-TemplateFile([string]$Rel, [string]$SourceRel) {
    $src = Join-OabPath $(if ($SourceRel) { $RepoRoot } else { $templateRoot }) $(if ($SourceRel) { $SourceRel } else { $Rel })
    $dst = Get-OabContained $VaultRoot $Rel 'Managed file'
    if ($null -eq (Get-OabAttributes $src)) { Add-Step 'MissingTemplate' $Rel 'template source missing'; return }
    $dstAttrs = Get-OabAttributes $dst
    if ($null -eq $dstAttrs) {
        Add-Step 'CreateFile' $Rel 'new managed file'
        if ($Apply) {
            [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dst))
            $null = Copy-VerifiedOabFile $src $dst
            $applied.Add([pscustomobject]@{ Action = 'CreateFile'; Path = $dst; BackupPath = $null })
        }
        return
    }
    if ($dstAttrs -band [IO.FileAttributes]::Directory) {
        Add-Step 'BlockedCollision' $Rel 'destination is a directory; not replaced'
        throw "Destination collision: $Rel is a directory."
    }
    if (Test-OabIdempotentCopy $src $dst) {
        Add-Step 'SkipIdentical' $Rel 'already installed (idempotent)'
        return
    }
    if ($Apply) {
        $backup = Backup-Existing $dst $Rel
        Add-Step 'ReplaceFile' $Rel 'user file differs; backed up before replacement'
        $null = Replace-OabFileTransactional $src $dst $VaultRoot $journalWork
        $applied.Add([pscustomobject]@{ Action = 'ReplaceFile'; Path = $dst; BackupPath = $backup })
    }
    else {
        Add-Step 'WouldReplace' $Rel 'differs from template; would back up then replace'
    }
}

function Get-Detected {
    $detected = [ordered]@{}
    if ($Mode -in @('OMP', 'Both')) {
        $detected.OmpHome = $(if ($OmpHome) { $OmpHome } elseif ($env:OMP_HOME) { $env:OMP_HOME } else { Join-Path $env:USERPROFILE '.omp' })
    }
    if ($Mode -in @('DSH', 'Both')) {
        $detected.DshHome = $(if ($DshHome) { $DshHome } elseif ($env:DSH_HOME) { $env:DSH_HOME } else { Join-Path $env:LOCALAPPDATA '<LOCALAPPDATA>\dsh-isolated' })
    }
    $detected
}

$pythonOk = $false
try {
    $ver = (& python --version 2>&1 | Out-String).Trim()
    $pythonOk = ($ver -match 'Python 3\.(1[0-9]|[2-9][0-9])')
}
catch { $pythonOk = $false }
$detected = Get-Detected

if (-not $Apply) {
    foreach ($rel in @('AGENTS.md', 'Memory/Index.md', 'Memory/Preferences.md',
                       'Workflows/Agent-Handover.md', 'Sessions/README.md',
                       'Documentation/Shared-Skills.md', 'Agent-Configs/OMP/recovery.md',
                       'Agent-Configs/DSH/baseline.md')) {
        Install-TemplateFile $rel
    }
    Install-TemplateFile 'Sessions/session_bridge.py' 'bridge/session_bridge.py'
    [pscustomobject][ordered]@{
        Mode = 'Preview'; VaultRoot = $VaultRoot
        SkillsRoot = $SkillsRoot
        SkillsRootMode = 'detection-only; no skill is installed or registered'
        Detected = $detected; PythonOk = $pythonOk
        Steps = @($steps); BackupRoot = $BackupRoot; RequiresApproval = $true
        Writes = 0
    }
    return
}

if (-not $pythonOk) { throw 'Python 3.10+ not found on PATH; installation aborted before changes.' }

$lock = $null
$script:ownershipExisted = $false
$script:ownershipBackupPath = $null
try {
    $lock = Acquire-OabVaultLock $VaultRoot
    foreach ($journalDir in @(Get-ChildItem -LiteralPath $journalWork -Directory -Filter 'journal-*' -ErrorAction SilentlyContinue)) {
        $note = Invoke-OabRecovery $journalDir.FullName $VaultRoot $journalWork
        if ($note -ne 'clean') { Write-Warning ('Recovered interrupted replace: ' + $note) }
    }

    $templateFiles = @('AGENTS.md', 'Memory/Index.md', 'Memory/Preferences.md',
                       'Workflows/Agent-Handover.md', 'Sessions/README.md',
                       'Documentation/Shared-Skills.md', 'Agent-Configs/OMP/recovery.md',
                       'Agent-Configs/DSH/baseline.md')
    foreach ($rel in $templateFiles) { Install-TemplateFile $rel }
    Install-TemplateFile 'Sessions/session_bridge.py' 'bridge/session_bridge.py'

    if ($Mode -in @('OMP', 'Both')) {
        Add-Step 'DetectOnly' $detected.OmpHome 'OMP adapter: pointer-only integration (no config rewrite)'
    }
    if ($Mode -in @('DSH', 'Both')) {
        Add-Step 'DetectOnly' $detected.DshHome 'DSH adapter: pointer-only integration (no config rewrite)'
    }

    if ($FixtureFailAfterStep) {
        if (-not $FixtureMode) { throw '-FixtureFailAfterStep is only available with -FixtureMode (test fixtures).' }
        throw "Simulated failure requested ($FixtureFailAfterStep); rolling back."
    }

    $ownershipPath = Join-OabPath $VaultRoot '.oab/ownership.json'
    if ($null -ne (Get-OabAttributes $ownershipPath)) {
        $script:ownershipExisted = $true
        $script:ownershipBackupPath = Backup-Existing $ownershipPath 'ownership.json'
    }
    $managed = @(
        foreach ($rel in @($templateFiles + 'Sessions/session_bridge.py')) {
            $abs = Get-OabContained $VaultRoot $rel 'Managed file'
            $fp = Get-OabFingerprint $abs
            [ordered]@{ Path = $rel; SHA256 = $fp.SHA256; Bytes = $fp.Bytes; ManagedBy = 'obsidian-agent-bridge' }
        }
    )
    $ownership = [ordered]@{
        SchemaVersion = 1; InstalledUtc = [DateTime]::UtcNow.ToString('o')
        Mode = $Mode; Detected = $detected
        Files = $managed
        Backups = @($backups | ForEach-Object { [ordered]@{ Path = $_.Path; BackupPath = $_.BackupPath } })
    }
    [void][IO.Directory]::CreateDirectory((Join-OabPath $VaultRoot '.oab'))
    $tmpOwnership = $ownershipPath + '.new'
    $payload = [Text.Encoding]::UTF8.GetBytes(($ownership | ConvertTo-Json -Depth 12))
    $stream = [IO.File]::Open($tmpOwnership, [IO.FileMode]::Create, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $stream.Write($payload, 0, $payload.Length); $stream.Flush($true) } finally { $stream.Dispose() }
    if ($null -ne (Get-OabAttributes $ownershipPath)) {
        [IO.File]::Delete($ownershipPath)
    }
    [IO.File]::Move($tmpOwnership, $ownershipPath)

    [pscustomobject][ordered]@{
        Mode = 'Apply'; VaultRoot = $VaultRoot; SkillsRoot = $SkillsRoot
        Detected = $detected; PythonOk = $pythonOk
        Steps = @($steps); BackupRoot = $BackupRoot; RequiresApproval = $false
        OwnershipManifest = $ownershipPath; Writes = @($applied).Count
    }
}
catch {
    if ($Apply) {
        $undone = Invoke-Rollback
        throw ('Installation failed and was rolled back (' + $undone + ' step(s) undone): ' + $_.Exception.Message)
    }
    throw
}
finally { Release-OabLock $lock }
