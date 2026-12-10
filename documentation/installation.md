# Installation and quick start

Windows-first. No administrator rights are needed, nothing is downloaded,
and no Windows execution policy is changed persistently.

## Prerequisites

- Windows with Windows PowerShell 5.1 or PowerShell 7.
- Python 3.10+ available as `python` on PATH. Check with `python --version`;
  a Microsoft Store stub that opens the Store is not an interpreter.
- Optional: OMP and/or DSH. This project never installs or modifies them.

## Plan first (dry-run)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Install.ps1 `
  -RepoRoot . -VaultRoot <VAULT_ROOT> -Mode Both `
  -SkillsRoot <SKILLS_ROOT> -OmpHome <OMP_HOME> -DshHome <DSH_HOME>
```

The plan prints every step (`CreateFile`, `ReplaceFile` with backup,
`SkipIdentical`, `DetectOnly`) and writes **nothing**: no lock file, no
directory, no recovery run. Modes: `OMP`, `DSH`, or `Both` (default).
`<SKILLS_ROOT>` is detection-only — no skill is installed or registered.

Agent home resolution: `-OmpHome` / `-DshHome` beat `OMP_HOME` / `DSH_HOME`
which beat the defaults (`<USERPROFILE>\.omp`, `<USERPROFILE>\.dsh`).

## Install

Re-run with `-Apply`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Install.ps1 `
  -RepoRoot . -VaultRoot <VAULT_ROOT> -Mode Both `
  -SkillsRoot <SKILLS_ROOT> -OmpHome <OMP_HOME> -DshHome <DSH_HOME> -Apply
```

Behaviour:

- A hash-verified backup of any differing user file is written under
  `<VAULT_ROOT>\.oab-backup\install-backup\` before it is replaced.
- Identical files are skipped; re-running is idempotent.
- Replacements are journaled: an interrupted replace is completed or rolled
  back on the next `-Apply`. Preview never recovers and never writes.
- Any failure rolls back only that run's changes and preserves a previous
  ownership manifest.
- Ownership is recorded in `<VAULT_ROOT>\.oab\ownership.json`.
- Install, uninstall and backup serialize on one vault-scoped lock
  (`<VAULT_ROOT>\.oab\oab.lock`); concurrent operations fail with a clear
  message instead of interleaving.

## Verify

```powershell
python skills\tools\verify_workspace.py --vault-root <VAULT_ROOT> `
  --skills-root <SKILLS_ROOT> `
  --skills-manifest <VAULT_ROOT>\Shared-Skills\manifest.json `
  --mcp-manifest <VAULT_ROOT>\MCP-Servers\manifest.json
```

Expected: `"ok": true`.

## Manual setup (no installer)

1. Copy the folders you need from `vault-template/` into your vault
   (`Memory/`, `Workflows/`, `Sessions/`, `Documentation/`, `Agent-Configs/`).
2. Copy `bridge/session_bridge.py` into `<vault>\Sessions\` — or keep it in
   this repository and always pass `--root <vault>\Sessions` together with
   `--vault-root <vault>` (see [Session Bridge](session-bridge.md)).
3. Generate the skill index (see [Shared skills](shared-skills.md)).
4. Diff before overwriting anything you already have; back up privately
   outside the vault; change one thing at a time and verify.

## Install and recovery workflow

```mermaid
flowchart TD
  P["Run Install.ps1 (no -Apply)"] --> PLAN["Read-only plan:<br/>steps + detected homes"]
  PLAN -->|"approve"| A["Run with -Apply"]
  A --> L["Acquire vault lock"]
  L --> R["Recover interrupted<br/>transaction journals"]
  R --> M["Back up + replace files<br/>(journaled)"]
  M --> O["Write ownership manifest"]
  O --> V["verify_workspace.py"]
  M -->|"any failure"| RB["Rollback this run<br/>restore backups"]
  RB --> F["Vault unchanged"]
  B["Backup-Vault.ps1 -Apply<br/>requires quiescent agents"] --> S["SHA-256 snapshot<br/>(atomic publish)"]
  S --> ST["Restore-Vault.ps1<br/>verified isolated stage"]
  ST --> C["Manual cutover<br/>(never automatic)"]
```

## Next steps

- Configure environment variables: [Configuration](configuration.md).
- Try the synthetic handover: [walkthrough](../examples/handoff-walkthrough.md).
- Remove everything again: [Uninstall](uninstall.md).
