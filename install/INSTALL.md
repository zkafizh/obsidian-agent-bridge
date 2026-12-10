# Installation (Windows-first, PowerShell 5.1+)

Portable installer for obsidian-agent-bridge. No administrator rights for
normal use, no downloads, no execution-policy changes. Scripts run with a
process-scoped bypass where needed (see Troubleshooting).

## Prerequisites

- Windows + Windows PowerShell 5.1 or newer (`powershell -NoProfile`).
- Python 3.10+ on PATH as `python` (a Microsoft Store stub named
  `python.exe` is not an interpreter; verify with `python --version`).
- Optional: OMP and/or DSH installed (detected, never installed by this tool).

## Plan first (dry-run, zero writes)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Install.ps1 `
  -RepoRoot . -VaultRoot <VAULT_ROOT> -Mode Both `
  -SkillsRoot <SKILLS_ROOT> -OmpHome <OMP_HOME> -DshHome <DSH_HOME>
```

Modes: `OMP` (OMP-only), `DSH` (DSH-only), `Both` (default). Custom agent
homes win over env (`OMP_HOME`, `DSH_HOME`), which win over the defaults
(OMP: `<USERPROFILE>\.omp`; DSH: `<USERPROFILE>\.dsh`). The plan lists every
step (CreateFile / ReplaceFile-with-backup / SkipIdentical / DetectOnly)
before anything changes. `<SKILLS_ROOT>` is detection-only: no skill is
installed or registered by this tool.

## Install (explicit approval = adding -Apply)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Install.ps1 `
  -RepoRoot . -VaultRoot <VAULT_ROOT> -Mode Both `
  -SkillsRoot <SKILLS_ROOT> -OmpHome <OMP_HOME> -DshHome <DSH_HOME> -Apply
```

Behaviour:

- Existing user files that differ from templates are hash-verified backups
  first (under `<VAULT_ROOT>\.oab-backup\install-backup\` or `-BackupRoot`),
  then replaced via staged temp-file move. Identical files are skipped
  (idempotent re-runs change nothing).
- Follows no junction/symlink: a reparse point anywhere in the vault path
  aborts the command fail-closed — including during preview.
- Replacements are journaled: a hash-verified rollback copy is written, the
  intent is journaled with fsync, the new file is placed by rename, then the
  journal clears. An interrupted replace is completed or rolled back on the
  next `-Apply`; preview never recovers and never mutates.
- Any failure during apply rolls back only this run's changes (created files
  are removed, replaced files restored from their verified backups) and
  leaves any previous ownership manifest intact.
- Ownership is recorded in `<VAULT_ROOT>\.oab\ownership.json` (vault-relative
  paths, hashes of all managed files, backup locations). User memory,
  checkpoints, projects and skills are never owned by the installer.
- Agent homes are detected only in Phase 3 (pointer integration); no agent
  config file is rewritten. See `adapters/install-integration.md`.

## Verify after install

```powershell
python skills\tools\verify_workspace.py --vault-root <VAULT_ROOT> `
  --skills-root <SKILLS_ROOT> --skills-manifest <VAULT_ROOT>\Shared-Skills\manifest.json `
  --mcp-manifest <VAULT_ROOT>\MCP-Servers\manifest.json
```

## Backup / restore (portable configuration scope)

```powershell
# Preview (default), then verified snapshot:
powershell -NoProfile -ExecutionPolicy Bypass -File .\recovery\Backup-Vault.ps1 `
  -VaultRoot <VAULT_ROOT> -BackupRoot <BACKUP_ROOT_OUTSIDE_VAULT> `
  -AgentHome <AGENT_HOME> -Agent OMP -SnapshotId <id>
powershell -NoProfile -ExecutionPolicy Bypass -File .\recovery\Backup-Vault.ps1 `
  -VaultRoot <VAULT_ROOT> -BackupRoot <BACKUP_ROOT_OUTSIDE_VAULT> `
  -AgentHome <AGENT_HOME> -Agent OMP -SnapshotId <id> -Apply -ConfirmQuiescent
```

Default scope copies vault registries/templates and fingerprints (hashes
only) credential-adjacent agent config. Native session stores and SQLite
databases are excluded. `-Apply` refuses while an agent process runs
(fail-closed; `-FixtureMode` exists only for isolated fixtures).

Restore stages a verified copy to a separate directory — it never writes
to a live vault or agent home:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\recovery\Restore-Vault.ps1 `
  -BackupRoot <BACKUP_ROOT> -SnapshotId <id> `
  -StageRoot <STAGE_ROOT> -RestoreId <id> -Apply
```

## Uninstall

```powershell
# Preview: shows owned/removable/modified. Modified files are preserved.
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Uninstall.ps1 -VaultRoot <VAULT_ROOT>
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Uninstall.ps1 -VaultRoot <VAULT_ROOT> -Apply
# Optional: also restore pre-install user files from recorded backups:
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Uninstall.ps1 -VaultRoot <VAULT_ROOT> -Apply -RestoreBackups
```

Only ownership-manifest files whose hashes still match are removed.
User-created memory, checkpoints, skills and projects always survive.
Metadata paths are vault-relative and containment-checked: absolute or
dot-segment paths in an edited manifest are rejected before anything is
touched. Deletion/restoration is staged and journaled, so an interrupted
uninstall is recovered on the next `-Apply`; a tampered journal fails
closed.

## Notes and limitations

- Windows PowerShell 5.1 is the baseline; pwsh 7 is exercised by the
  fixture suite where installed.
- Processes/locks: a `.lock` file serializes install/uninstall/backup/
  restore per root; concurrent runs fail with a clear message. An orphaned
  lock is taken over only after 60 seconds with an exclusive-open proof.
- Power-loss atomicity is not claimed beyond a same-volume rename plus the
  transaction journal; the retained rollback copy is the recovery path.
- Live agent compatibility is documented in `adapters/`; fixture tests
  prove mechanisms, not live behaviour.
