#requires -Version 5.1
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Portable recovery/install common helpers (obsidian-agent-bridge, MIT).
# Carries over the verified live design (strict path validation, reparse
# rejection, CreateNew writes, hash-after-copy, sidecar refusal) in portable
# form: every root is an explicit parameter; nothing assumes a machine layout.

function Assert-OabRawRoot([string]$Raw, [string]$Label) {
    if ($Raw -match '(^|[\\/])\.\.([\\/]|$)' -or $Raw -match '(^|[\\/])\.([\\/]|$)') {
        throw "$Label contains a dot segment; pass a normalized absolute path."
    }
}

function Assert-OabId([string]$Id) {
    if ($Id -notmatch '\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\z') { throw 'Invalid identifier.' }
}

function Join-OabPath([string]$Base, [string]$Relative) {
    if (-not $Relative -or $Relative -match '[\\:]') { throw 'Invalid relative path.' }
    foreach ($part in $Relative.Split('/')) {
        if ($part -in @('', '.', '..') -or $part -match '[<>"|?*\x00-\x1F]|[. ]$|^(?:CON|PRN|AUX|NUL|COM[0-9\u00b9\u00b2\u00b3]|LPT[0-9\u00b9\u00b2\u00b3])(?:\.|$)') {
            throw 'Unsafe path component.'
        }
    }
    Join-Path $Base ($Relative.Replace('/', '\'))
}

function Get-OabAttributes([string]$Path) {
    # Absolute local-drive requirement (rejects relative, drive-relative, UNC,
    # device namespaces and forward-slash spellings), plus a format check.
    if ($Path -notmatch '^[A-Za-z]:\\') { throw 'Expected a normalized local drive path.' }
    try { $null = [IO.Path]::GetFullPath($Path) } catch { throw 'Expected a normalized local drive path.' }
    # Strict GetFullPath string equality is deliberately NOT required: Windows
    # 8.3 short aliases (e.g. RUNNER~1) canonicalize to their long form, so
    # equality rejects legitimate absolute paths (CI portability fix). The
    # invariants it used to backstop stay enforced elsewhere:
    #   - traversal and unsafe segments ('.', '..', trailing dot/space,
    #     reserved names, ':', '\') -> rejected per component by Join-OabPath;
    #   - reparse points/junctions   -> rejected per segment below;
    #   - authorized-root containment -> Get-OabContained/Get-OabRelativePath
    #     canonicalize BOTH sides with GetFullPath before comparing;
    #   - shared operation lock       -> Acquire-OabVaultLock canonicalizes the
    #     vault root, so short/long aliases map to one lock file.
    $current = [IO.Path]::GetPathRoot($Path)
    $attrs = [IO.File]::GetAttributes($current)
    foreach ($part in $Path.Substring($current.Length).Split('\')) {
        if (-not $part) { continue }
        $current = Join-OabPath $current $part
        try { $attrs = [IO.File]::GetAttributes($current) }
        catch [IO.FileNotFoundException] { return $null }
        catch [IO.DirectoryNotFoundException] { return $null }
        if ($attrs -band [IO.FileAttributes]::ReparsePoint) { throw 'Reparse point in path.' }
    }
    $attrs
}

function Get-OabFingerprint([string]$Path) {
    $file = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    $hash = [Security.Cryptography.SHA256]::Create()
    try { [pscustomobject]@{ Bytes = $file.Length; SHA256 = [BitConverter]::ToString($hash.ComputeHash($file)).Replace('-', '') } }
    finally { $hash.Dispose(); $file.Dispose() }
}

function Read-OabJson([string]$Path) {
    $attrs = Get-OabAttributes $Path
    if ($null -eq $attrs -or ($attrs -band [IO.FileAttributes]::Directory)) { throw 'JSON input file is missing.' }
    try { Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json -ErrorAction Stop }
    catch { throw 'Invalid JSON; input contents omitted.' }
}

function Write-NewOabJson([string]$Path, $Value) {
    $payload = [Text.Encoding]::UTF8.GetBytes(($Value | ConvertTo-Json -Depth 12))
    $file = [IO.File]::Open($Path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $file.Write($payload, 0, $payload.Length) } finally { $file.Dispose() }
}

function Copy-VerifiedOabFile([string]$From, [string]$To) {
    $null = Get-OabAttributes $From
    $null = Get-OabAttributes $To
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($To))
    $src = [IO.File]::Open($From, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::Read)
    $hash = [Security.Cryptography.SHA256]::Create()
    try {
        $length = $src.Length
        $digest = [BitConverter]::ToString($hash.ComputeHash($src)).Replace('-', '')
        $src.Position = 0
        $dst = [IO.File]::Open($To, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try { $src.CopyTo($dst) } finally { $dst.Dispose() }
        $check = Get-OabFingerprint $To
        if ($check.Bytes -ne $length -or $check.SHA256 -ne $digest) { throw 'Source-to-copy hash verification failed.' }
        $check
    }
    finally { $hash.Dispose(); $src.Dispose() }
}

function Test-OabExcludedName([string]$Name) {
    # Credential-shaped and cache names are never archivable in the default
    # portable configuration backup (Phase 3 scope).
    $Name -match '(?i)^(?:\.git|\.env(?:\..*)?|node_modules|cache|\.cache|__pycache__|\.venv|venv|credentials?|auth(?:[._-].*)?|.*(?:credential|token|secret|password|pairing|relay-device).*|.*\.(?:pem|key|pfx|p12|log|age))$'
}

function Test-OabSqliteName([string]$Name) {
    $Name -match '\.(?:db|sqlite|sqlite3)(?:-(?:journal|wal|shm))?$'
}

function Assert-OabNoSidecars([string]$Path) {
    foreach ($suffix in @('-wal', '-shm', '-journal')) {
        if ($null -ne (Get-OabAttributes "$Path$suffix")) {
            throw 'SQLite sidecars present; consistent offline snapshot required.'
        }
    }
}

function Assert-OabReadable([string]$Path) {
    try {
        $stream = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None)
        $stream.Dispose()
    }
    catch {
        throw 'File is locked or unreadable; close the owning agent and retry.'
    }
}

function New-OabStage([string]$Parent, [string]$Id) {
    Assert-OabId $Id
    [void][IO.Directory]::CreateDirectory($Parent)
    $target = Join-OabPath $Parent $Id
    if ($null -ne (Get-OabAttributes $target)) { throw 'Stage already exists; do not overwrite it.' }
    $partial = Join-OabPath $Parent ('.partial-' + [Guid]::NewGuid().ToString('N'))
    [void][IO.Directory]::CreateDirectory($partial)
    [pscustomobject]@{ Target = $target; Partial = $partial }
}

function Acquire-OabLock([string]$Dir, [string]$Name) {
    [void][IO.Directory]::CreateDirectory($Dir)
    $lockPath = Join-OabPath $Dir ($Name + '.lock')
    try {
        $stream = [IO.File]::Open($lockPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    }
    catch {
        # Stale-lock takeover: a crashed holder leaves the file behind but
        # no process holds it open. Only take over when the file is freely
        # openable (exclusive) AND older than 60s, so a live holder's lock
        # is never stolen; then recreate exclusively.
        $taken = $false
        try {
            $info = [IO.FileInfo]::new($lockPath)
            if ($info.Exists -and (([DateTime]::UtcNow - $info.LastWriteTimeUtc).TotalSeconds -gt 60)) {
                $probe = [IO.File]::Open($lockPath, [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
                $probe.Dispose()
                [IO.File]::Delete($lockPath)
                $stream = [IO.File]::Open($lockPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
                $taken = $true
            }
        }
        catch { $taken = $false }
        if (-not $taken) { throw 'Another obsidian-agent-bridge operation holds the lock; wait for it to finish.' }
    }
    [pscustomobject]@{ Path = $lockPath; Stream = $stream }
}

function Release-OabLock($Lock) {
    if ($null -ne $Lock) {
        try { $Lock.Stream.Dispose() } catch {}
        try { [IO.File]::Delete($Lock.Path) } catch {}
    }
}

# Canonical vault-scoped operation lock (Phase 4.2 / C1): install, uninstall
# and backup all serialize on THIS single file inside <vault>/.oab, so no
# operation can bypass another regardless of custom backup roots. Lock order
# is always: vault lock first, then any per-root lock (no cycles).
function Acquire-OabVaultLock([string]$VaultRoot) {
    Acquire-OabLock (Join-OabPath ([IO.Path]::GetFullPath($VaultRoot)) '.oab') 'oab'
}

function Get-OabAgentProcesses {
    $names = @()
    foreach ($proc in @(Get-Process -ErrorAction SilentlyContinue)) {
        if ($proc.ProcessName -match '^(DeepSeek Harness|dsh(?:$|-)|omp(?:$|-))') { $names += $proc.ProcessName }
    }
    @($names | Select-Object -Unique)
}

function Test-OabIdempotentCopy([string]$From, [string]$To) {
    if ($null -eq (Get-OabAttributes $To)) { return $false }
    $a = Get-OabFingerprint $From
    $b = Get-OabFingerprint $To
    ($a.Bytes -eq $b.Bytes -and $a.SHA256 -eq $b.SHA256)
}

# --- Transactional replace (Phase 4 hardening) ---
# Failure windows of plain delete+move: crash between delete and move loses
# the target. This journaled variant (1) verifies a retained rollback copy,
# (2) journals intent+hashes with fsync before touching the target,
# (3) places the new content via temp+rename, (4) clears the journal.
# A crash after (2) is recoverable: Invoke-OabRecovery (run under lock at
# the start of install/uninstall/backup/restore) completes or rolls back
# from the journal. No power-loss atomicity is claimed beyond one
# directory rename on the same volume; the retained backup copy is the
# durable fallback.
function Write-OabJournal([string]$JournalDir, $Record) {
    [void][IO.Directory]::CreateDirectory($JournalDir)
    $path = Join-OabPath $JournalDir 'replace-journal.json'
    $payload = [Text.Encoding]::UTF8.GetBytes(($Record | ConvertTo-Json -Depth 12))
    $stream = [IO.File]::Open($path, [IO.FileMode]::Create, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $stream.Write($payload, 0, $payload.Length); $stream.Flush($true) } finally { $stream.Dispose() }
    $path
}

# --- Root containment (Phase 4.1) ---
# Untrusted metadata (journal/ownership/snapshot) may only name paths that are
# RELATIVE to caller-authorized roots. Hashes select a recovery branch;
# containment is the authorization.
function Get-OabRelativePath([string]$Base, [string]$Path) {
    $baseFull = [IO.Path]::GetFullPath($Base).TrimEnd('\')
    $pathFull = [IO.Path]::GetFullPath($Path)
    if ($pathFull.StartsWith($baseFull + '\', [StringComparison]::OrdinalIgnoreCase)) {
        return $pathFull.Substring($baseFull.Length + 1).Replace('\', '/')
    }
    if ($pathFull -ieq $baseFull) { return '' }
    throw 'Path is not inside its base directory.'
}

function Assert-OabRelative([string]$Relative, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($Relative)) { throw "$Label is empty." }
    if ($Relative -match '^[A-Za-z]:' -or $Relative.StartsWith('\') -or $Relative.Contains(':')) {
        throw "$Label must be relative, not absolute."
    }
    $null = Join-OabPath 'C:\oab-root-probe' $Relative
}

function Get-OabContained([string]$Root, [string]$Relative, [string]$Label) {
    Assert-OabRelative $Relative $Label
    $rootFull = [IO.Path]::GetFullPath($Root).TrimEnd('\')
    $full = [IO.Path]::GetFullPath((Join-OabPath $rootFull $Relative))
    if (-not $full.StartsWith($rootFull + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw "$Label escapes its authorized root."
    }
    $null = Get-OabAttributes $full
    $full
}

function Assert-OabJournalSchema($Record) {
    if ($null -eq $Record -or $Record -isnot [pscustomobject]) { throw 'Journal is not an object.' }
    $keys = @($Record.PSObject.Properties.Name | Sort-Object) -join ','
    $expected = @('NewSHA256', 'OldSHA256', 'RollbackRel', 'TargetRel', 'TempRel', 'Version') | Sort-Object
    if ($keys -ne ($expected -join ',')) { throw 'Journal schema is not recognized.' }
    if ($Record.Version -ne 2) { throw 'Unsupported journal version.' }
    foreach ($name in @('TargetRel', 'TempRel', 'RollbackRel', 'NewSHA256', 'OldSHA256')) {
        if ($Record.$name -isnot [string]) { throw "Journal field $name must be text." }
    }
    if ($Record.NewSHA256 -notmatch '\A[0-9a-fA-F]{64}\z') { throw 'Journal NewSHA256 is malformed.' }
    if ($Record.OldSHA256 -ne '' -and $Record.OldSHA256 -notmatch '\A[0-9a-fA-F]{64}\z') {
        throw 'Journal OldSHA256 is malformed.'
    }
    if ($Record.TempRel -notmatch '\A(.+)\.oab-tmp-[0-9a-f]{32}\z') { throw 'Journal TempRel is malformed.' }
    if ($Record.RollbackRel -notmatch '\Arollback-[0-9a-f]{32}\.bak\z') { throw 'Journal RollbackRel is malformed.' }
    if (-not ($Record.TempRel.StartsWith($Record.TargetRel + '.oab-tmp-'))) {
        throw 'Journal TempRel does not sit beside its target.'
    }
}

function Write-OabJournal([string]$JournalDir, $Record) {
    [void][IO.Directory]::CreateDirectory($JournalDir)
    $path = Join-OabPath $JournalDir 'replace-journal.json'
    $payload = [Text.Encoding]::UTF8.GetBytes(($Record | ConvertTo-Json -Depth 12))
    $stream = [IO.File]::Open($path, [IO.FileMode]::Create, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $stream.Write($payload, 0, $payload.Length); $stream.Flush($true) } finally { $stream.Dispose() }
    $path
}

function Remove-OabJournalFileOnly([string]$JournalDir, [string]$JournalPath) {
    try { [IO.File]::Delete($JournalPath) } catch {}
    try { [IO.Directory]::Delete($JournalDir, $false) } catch {}
}

# Separate helper so crash fixtures can halt exactly at the move boundary
# without any production switch.
function Move-OabStagedFile([string]$From, [string]$To) {
    if ($null -ne (Get-OabAttributes $To)) { [IO.File]::Delete($To) }
    [IO.File]::Move($From, $To)
}

function Invoke-OabRecovery([string]$JournalDir, [string]$TargetRoot, [string]$WorkRoot) {
    if ([string]::IsNullOrWhiteSpace($TargetRoot) -or [string]::IsNullOrWhiteSpace($WorkRoot)) {
        throw 'Recovery requires explicit TargetRoot and WorkRoot.'
    }
    $workFull = [IO.Path]::GetFullPath($WorkRoot).TrimEnd('\')
    $journalFull = [IO.Path]::GetFullPath($JournalDir)
    if ([IO.Path]::GetDirectoryName($journalFull).TrimEnd('\') -ne $workFull -or
        [IO.Path]::GetFileName($journalFull) -notmatch '\Ajournal-[0-9a-f]{32}\z') {
        throw 'Recovery journal directory is not an authorized work-root journal.'
    }
    $journalPath = Join-OabPath $journalFull 'replace-journal.json'
    if ($null -eq (Get-OabAttributes $journalPath)) { return 'clean' }
    $record = Read-OabJson $journalPath
    Assert-OabJournalSchema $record
    $target = Get-OabContained $TargetRoot $record.TargetRel 'Journal target'
    $temp = Get-OabContained $TargetRoot $record.TempRel 'Journal temp file'
    $rollback = Get-OabContained $workFull $record.RollbackRel 'Journal rollback copy'
    $newHash = $record.NewSHA256
    $oldHash = $record.OldSHA256
    $actions = [Collections.Generic.List[string]]::new()
    if ($null -ne (Get-OabAttributes $target) -and (Get-OabFingerprint $target).SHA256 -eq $newHash) {
        $actions.Add('completed-new-content')
    }
    elseif ($null -ne (Get-OabAttributes $temp) -and (Get-OabFingerprint $temp).SHA256 -eq $newHash) {
        Move-OabStagedFile $temp $target
        $actions.Add('completed-from-temp')
    }
    elseif ($null -ne (Get-OabAttributes $rollback) -and (Get-OabFingerprint $rollback).SHA256 -eq $oldHash) {
        if ($null -ne (Get-OabAttributes $target)) { [IO.File]::Delete($target) }
        [IO.File]::Copy($rollback, $target)
        $actions.Add('restored-rollback-copy')
    }
    else {
        throw 'Journal present but neither the new content nor the rollback copy verifies; refusing to guess.'
    }
    Remove-OabJournalFileOnly $journalFull $journalPath
    ($actions -join ',')
}

function Replace-OabFileTransactional([string]$From, [string]$To, [string]$TargetRoot, [string]$WorkDir) {
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($To))
    [void][IO.Directory]::CreateDirectory($WorkDir)
    $guid = [Guid]::NewGuid().ToString('N')
    $tmp = $To + '.oab-tmp-' + $guid
    $rollback = Join-OabPath $WorkDir ('rollback-' + $guid + '.bak')
    $journalDir = Join-OabPath $WorkDir ('journal-' + $guid)
    $targetRel = Get-OabRelativePath $TargetRoot $To
    $tempRel = $targetRel + '.oab-tmp-' + $guid
    $rollbackRel = 'rollback-' + $guid + '.bak'
    $oldFp = $null
    if ($null -ne (Get-OabAttributes $To)) { $oldFp = Copy-VerifiedOabFile $To $rollback }
    $newFp = Copy-VerifiedOabFile $From $tmp
    $record = [pscustomobject][ordered]@{
        Version = 2; TargetRel = $targetRel; TempRel = $tempRel; RollbackRel = $rollbackRel
        OldSHA256 = $(if ($null -ne $oldFp) { $oldFp.SHA256 } else { '' }); NewSHA256 = $newFp.SHA256
    }
    Assert-OabJournalSchema $record
    $journalPath = Write-OabJournal $journalDir $record
    Move-OabStagedFile $tmp $To
    $placed = Get-OabFingerprint $To
    if ($placed.SHA256 -ne $newFp.SHA256) { throw 'Post-replace hash verification failed.' }
    Remove-OabJournalFileOnly $journalDir $journalPath
    try { [IO.File]::Delete($rollback) } catch {}
    $placed
}
