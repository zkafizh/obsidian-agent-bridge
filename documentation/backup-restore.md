# Backup and restore

Portable configuration snapshots with SHA-256 manifests. Preview by
default; nothing is written until you pass `-Apply`.

## What the default scope covers

- **Copied** (hash-verified): vault `AGENTS.md`, memory index and
  preferences, handover workflow, Session Bridge README, skills/MCP
  manifests, plugin registries.
- **Fingerprinted only** (SHA-256 + size, bytes never copied): OMP
  `agent/mcp.json`, `agent/config.yml`, `agent/lsp.json`,
  `agent/models.yml`; DSH `profiles/<desktop|web>/{package.json,cordis.yml,cordis.patch.yml}`.
- **Excluded by design**: native session stores, SQLite databases (any
  `*.db` aborts the plan), credential-shaped filenames, caches, logs.

A future sensitive-backup mode would need separate design and explicit
authorization; it does not exist in v0.1.0.

## Create a snapshot

```powershell
# Preview (read-only: no lock, no directory, no recovery):
powershell -NoProfile -ExecutionPolicy Bypass -File .\recovery\Backup-Vault.ps1 `
  -VaultRoot <VAULT_ROOT> -BackupRoot <BACKUP_ROOT> `
  -AgentHome <AGENT_HOME> -Agent OMP -SnapshotId my-snapshot

# Apply (requires explicit quiescence confirmation):
powershell -NoProfile -ExecutionPolicy Bypass -File .\recovery\Backup-Vault.ps1 `
  -VaultRoot <VAULT_ROOT> -BackupRoot <BACKUP_ROOT> `
  -AgentHome <AGENT_HOME> -Agent OMP -SnapshotId my-snapshot `
  -Apply -ConfirmQuiescent
```

Fail-closed gates for `-Apply`:

- an OMP/DSH process running (close the agent first);
- locked inputs;
- SQLite `-wal`/`-shm`/`-journal` sidecars;
- configuration that changed during the backup;
- any reparse point (junction/symlink) in a path.

Snapshots publish atomically (staged `.partial-*` directory, then rename)
into `<BACKUP_ROOT>\<SnapshotId>\` with `snapshot.json` listing every file's
SHA-256. Existing snapshots are never overwritten.

## Restore (isolated staging only)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\recovery\Restore-Vault.ps1 `
  -BackupRoot <BACKUP_ROOT> -SnapshotId my-snapshot `
  -StageRoot <STAGE_ROOT> -RestoreId my-restore -Apply
```

Restore re-verifies every payload hash and writes a **staged copy** under
`<STAGE_ROOT>` with `restore-plan.json` (`RequiresExplicitCutover: true`).
It never writes to a live vault or agent home — cutover is a separate,
deliberate manual step.

## Concurrent operations

Install, uninstall and backup share one vault-scoped lock
(`<vault>\.oab\oab.lock`), so a backup cannot capture a vault mid-install.
Restore locks its own stage root. Blocked operations fail with a lock
message and change nothing; an orphaned lock from a crashed process is
taken over only after 60 seconds and only when an exclusive-open probe
proves no live holder.
