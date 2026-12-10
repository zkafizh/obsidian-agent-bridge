# Configuration

The toolkit has no configuration file of its own. Everything is explicit
parameters plus a few environment variables.

## Environment variables

| Variable | Used by | Meaning |
| --- | --- | --- |
| `OAB_VAULT_ROOT` | Session Bridge | Authorized vault root. Implies sessions root `<vault>/Sessions` when `--root` is not given. |
| `OAB_SESSIONS_ROOT` | Session Bridge | Custom sessions directory. Requires `OAB_VAULT_ROOT` (or `--vault-root`) for `save`/`export`. |
| `OMP_HOME` | Installer | OMP home when `-OmpHome` is not passed. |
| `DSH_HOME` | Installer | DSH home when `-DshHome` is not passed. |

## Command-line flags (installer)

| Flag | Meaning |
| --- | --- |
| `-RepoRoot` | Path to this repository (templates and bridge source). |
| `-VaultRoot` | Target vault. Required. |
| `-Mode OMP\|DSH\|Both` | Which adapters to detect (default `Both`). |
| `-SkillsRoot` | Skills root for detection only; nothing is installed. |
| `-OmpHome`, `-DshHome` | Explicit agent homes (override env). |
| `-BackupRoot` | Where install backups go (default `<vault>\.oab-backup`). |
| `-Apply` | Perform the install. Without it the run is a read-only plan. |

Test-only switches (`-FixtureMode`, `-FixtureFailAfterStep`) exist for the
fixture suite; `-FixtureFailAfterStep` refuses to run without
`-FixtureMode`. Do not use them outside tests.

## Session Bridge flags

| Flag | Meaning |
| --- | --- |
| `--root <dir>` | Sessions directory (overrides env; default: the directory containing `session_bridge.py`). |
| `--vault-root <dir>` | Authorized vault root; required for custom sessions roots. |
| `--input <file\|->` | Reviewed JSON file outside the vault, or `-` for stdin. |
| `--reviewed` | Mandatory confirmation gate for `save` and `export`. |

See [Session Bridge](session-bridge.md) for the containment rules.

## Backup and restore parameters

`Backup-Vault.ps1`: `-VaultRoot`, `-BackupRoot`, `-AgentHome`,
`-Agent OMP|DSH`, `-SnapshotId`, `-Apply`, `-ConfirmQuiescent`
(mandatory for apply), `-FixtureMode` (tests only).
`Restore-Vault.ps1`: `-BackupRoot`, `-SnapshotId`, `-StageRoot`,
`-RestoreId`, `-Apply`.
See [Backup and restore](backup-restore.md).
