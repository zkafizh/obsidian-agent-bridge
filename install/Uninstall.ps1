#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$VaultRoot,
    [switch]$Apply,
    [switch]$RestoreBackups
)

# Safe uninstaller (Phase 4.1). Preview is strictly read-only. -Apply stages a
# hash-verified copy of every file it will delete or overwrite BEFORE touching
# anything, journals that plan, then applies it; any failure restores the
# staged copies (all-or-nothing). A crash is recovered on the next -Apply from
# the journal. Only ownership-manifest files whose hashes still match are
# removed; modified files and user data are preserved. All metadata paths are
# validated against the vault root — hashes never authorize a path.

. (Join-Path $PSScriptRoot '..\recovery\Recovery.Common.ps1')
Assert-OabRawRoot $VaultRoot 'VaultRoot'
$VaultRoot = [IO.Path]::GetFullPath($VaultRoot)
$ownershipPath = Get-OabContained $VaultRoot '.oab/ownership.json' 'Ownership manifest'
$stateDir = Get-OabContained $VaultRoot '.oab' 'State directory'
$journalWork = Get-OabContained $VaultRoot '.oab-backup/journal-work' 'Journal work root'

function Assert-OabOwnership($Record) {
    if ($null -eq $Record -or $Record -isnot [pscustomobject]) { throw 'Ownership manifest is not an object.' }
    $allowed = @('SchemaVersion', 'InstalledUtc', 'Mode', 'Detected', 'Files', 'Backups')
    foreach ($name in $Record.PSObject.Properties.Name) {
        if ($name -notin $allowed) { throw "Unexpected ownership field: $name" }
    }
    if ($Record.SchemaVersion -ne 1) { throw 'Unsupported ownership schema.' }
    if ($Record.Files -isnot [array] -or -not $Record.Files.Count) { throw 'Ownership manifest has no files.' }
    $seen = @{}
    foreach ($entry in $Record.Files) {
        foreach ($name in @('Path', 'SHA256', 'Bytes', 'ManagedBy')) {
            if ($null -eq $entry.PSObject.Properties[$name]) { throw "Ownership entry missing $name" }
        }
        $null = Get-OabContained $VaultRoot $entry.Path 'Ownership entry'
        if ($entry.SHA256 -notmatch '\A[0-9a-fA-F]{64}\z' -or $entry.Bytes -lt 0) { throw 'Ownership entry hash/size malformed.' }
        if ($seen.ContainsKey($entry.Path)) { throw 'Ownership manifest has duplicate entries.' }
        $seen[$entry.Path] = $true
    }
    if ($null -ne $Record.PSObject.Properties['Backups'] -and $null -ne $Record.Backups) {
        foreach ($backup in $Record.Backups) {
            $null = Get-OabContained $VaultRoot $backup.Path 'Ownership backup target'
            $null = Get-OabContained $VaultRoot $backup.BackupPath 'Ownership backup source'
        }
    }
}

function Get-UninstallPlan {
    $ownership = Read-OabJson $ownershipPath
    Assert-OabOwnership $ownership
    $removable = [Collections.Generic.List[object]]::new()
    $modified = [Collections.Generic.List[string]]::new()
    foreach ($entry in $ownership.Files) {
        $abs = Get-OabContained $VaultRoot $entry.Path 'Ownership entry'
        $attrs = Get-OabAttributes $abs
        if ($null -eq $attrs) { continue }
        if ($attrs -band [IO.FileAttributes]::Directory) { $modified.Add($entry.Path); continue }
        $fp = Get-OabFingerprint $abs
        if ($fp.SHA256 -eq $entry.SHA256 -and $fp.Bytes -eq $entry.Bytes) {
            $removable.Add([pscustomobject]@{ Path = $entry.Path; Abs = $abs })
        }
        else { $modified.Add($entry.Path) }
    }
    $restores = [Collections.Generic.List[object]]::new()
    if ($RestoreBackups -and $null -ne $ownership.PSObject.Properties['Backups']) {
        foreach ($backup in @($ownership.Backups)) {
            $src = Get-OabContained $VaultRoot $backup.BackupPath 'Ownership backup source'
            $dst = Get-OabContained $VaultRoot $backup.Path 'Ownership backup target'
            if ($null -ne (Get-OabAttributes $src)) {
                $restores.Add([pscustomobject]@{ Path = $backup.Path; Source = $src; Dest = $dst })
            }
        }
    }
    [pscustomobject]@{ Ownership = $ownership; Removable = $removable; Modified = $modified; Restores = $restores }
}

function Restore-OabUninstallJournal([string]$JournalDir) {
    $journalFile = Join-OabPath $JournalDir 'uninstall-journal.json'
    if ($null -eq (Get-OabAttributes $journalFile)) { return 'clean' }
    $record = Read-OabJson $journalFile
    if ($record.Version -ne 1 -or $record.Files -isnot [array]) { throw 'Uninstall journal schema is not recognized.' }
    foreach ($entry in $record.Files) {
        $backup = Get-OabContained $JournalDir $entry.BackupName 'Uninstall journal backup'
        $target = Get-OabContained $VaultRoot $entry.Path 'Uninstall journal target'
        if ($null -eq (Get-OabAttributes $backup)) { continue }
        if ((Get-OabFingerprint $backup).SHA256 -ne $entry.SHA256) {
            throw 'Uninstall journal backup does not verify; refusing to guess.'
        }
        if ($null -eq (Get-OabAttributes $target)) { [IO.File]::Copy($backup, $target) }
    }
    [IO.File]::Delete($journalFile)
    Get-ChildItem -LiteralPath $JournalDir -Filter '*.bak' -File -ErrorAction SilentlyContinue |
        ForEach-Object { [IO.File]::Delete($_.FullName) }
    try { [IO.Directory]::Delete($JournalDir, $false) } catch {}
    'restored'
}

if ($null -eq (Get-OabAttributes $ownershipPath)) {
    [pscustomobject]@{ Mode = 'Preview'; Owned = 0; Removable = 0; Removed = 0
        Modified = @(); Note = 'No ownership manifest found; nothing to remove.' }
    return
}

if (-not $Apply) {
    $plan = Get-UninstallPlan
    [pscustomobject][ordered]@{
        Mode = 'Preview'; Owned = @($plan.Ownership.Files).Count
        Removable = @($plan.Removable).Count; Removed = 0
        Modified = @($plan.Modified | Sort-Object -Unique)
        Restorable = @($plan.Restores).Count; Writes = 0
    }
    return
}

$lock = $null
$journalDir = $null
try {
    $lock = Acquire-OabVaultLock $VaultRoot
    foreach ($dir in @(Get-ChildItem -LiteralPath $journalWork -Directory -Filter 'journal-*' -ErrorAction SilentlyContinue)) {
        $note = Invoke-OabRecovery $dir.FullName $VaultRoot $journalWork
        if ($note -ne 'clean') { Write-Warning ('Recovered interrupted replace: ' + $note) }
    }
    foreach ($dir in @(Get-ChildItem -LiteralPath $stateDir -Directory -Filter 'uninstall-*' -ErrorAction SilentlyContinue)) {
        $note = Restore-OabUninstallJournal $dir.FullName
        if ($note -ne 'clean') { Write-Warning 'Recovered interrupted uninstall (files restored).' }
    }

    $plan = Get-UninstallPlan
    $guid = [Guid]::NewGuid().ToString('N')
    $journalDir = Get-OabContained $stateDir ('uninstall-' + $guid) 'Uninstall journal directory'
    [void][IO.Directory]::CreateDirectory($journalDir)

    $entries = [Collections.Generic.List[object]]::new()
    $index = 0
    foreach ($item in @($plan.Removable)) {
        $index++
        $name = ('{0:d3}.bak' -f $index)
        $fp = Copy-VerifiedOabFile $item.Abs (Join-OabPath $journalDir $name)
        $entries.Add([ordered]@{ Path = $item.Path; BackupName = $name; SHA256 = $fp.SHA256 })
    }
    foreach ($item in @($plan.Restores)) {
        if ($null -eq (Get-OabAttributes $item.Dest)) { continue }
        $index++
        $name = ('{0:d3}.bak' -f $index)
        $fp = Copy-VerifiedOabFile $item.Dest (Join-OabPath $journalDir $name)
        $entries.Add([ordered]@{ Path = $item.Path; BackupName = $name; SHA256 = $fp.SHA256 })
    }
    $journalFile = Join-OabPath $journalDir 'uninstall-journal.json'
    $payload = [Text.Encoding]::UTF8.GetBytes(([ordered]@{
        Version = 1; Files = @($entries) } | ConvertTo-Json -Depth 12))
    $stream = [IO.File]::Open($journalFile, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $stream.Write($payload, 0, $payload.Length); $stream.Flush($true) } finally { $stream.Dispose() }

    try {
        foreach ($item in @($plan.Removable)) { [IO.File]::Delete($item.Abs) }
        foreach ($item in @($plan.Restores)) { [IO.File]::Copy($item.Source, $item.Dest, $true) }
    }
    catch {
        $restored = Restore-OabUninstallJournal $journalDir
        throw ('Uninstall failed; staged files ' + $restored + ': ' + $_.Exception.Message)
    }

    [IO.File]::Delete($journalFile)
    Get-ChildItem -LiteralPath $journalDir -Filter '*.bak' -File -ErrorAction SilentlyContinue |
        ForEach-Object { [IO.File]::Delete($_.FullName) }
    try { [IO.Directory]::Delete($journalDir, $false) } catch {}
    [IO.File]::Delete($ownershipPath)

    $result = [ordered]@{
        Mode = 'Apply'; Owned = @($plan.Ownership.Files).Count
        Removable = @($plan.Removable).Count; Removed = @($plan.Removable).Count
        Modified = @($plan.Modified | Sort-Object -Unique)
        Restorable = @($plan.Restores).Count; RestoredFromBackup = @($plan.Restores).Count
        Writes = @($plan.Removable).Count
    }
    Release-OabLock $lock
    $lock = $null
    try { [IO.Directory]::Delete($stateDir, $false) } catch {}
    [pscustomobject]$result
}
finally { Release-OabLock $lock }
