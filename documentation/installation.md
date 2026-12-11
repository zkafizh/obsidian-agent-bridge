# Installation and quick start

Windows-first. No administrator rights are needed, nothing is downloaded,
and no Windows execution policy is changed persistently.

## Prerequisites

- Windows with Windows PowerShell 5.1 or PowerShell 7.
- Python 3.10+ available as `python` on PATH. Check with `python --version`;
  a Microsoft Store stub that opens the Store is not an interpreter.
- `git` for cloning.
- Optional: OMP and/or DSH. This project never installs or modifies them.

## Quick start (copy-paste)

Run the whole block in a fresh PowerShell window. It uses only synthetic
example data and writes to a throwaway directory under `%TEMP%`; nothing
touches an existing vault, agent configuration, or credentials.

```powershell
# 0. Get the code
git clone https://github.com/zkafizh/obsidian-agent-bridge.git
cd obsidian-agent-bridge

# 1. Example workspace locations (edit these four for real use)
$RepoRoot    = (Get-Location).Path
$VaultRoot   = "$env:TEMP\oab-quickstart\vault"
$SkillsRoot  = "$env:TEMP\oab-quickstart\skills"
$OmpHome     = "$env:USERPROFILE\.omp"   # OMP home; adjust if yours differs
$DshHome     = "$env:USERPROFILE\.dsh"   # DSH home; adjust if yours differs
Remove-Item -Recurse -Force "$env:TEMP\oab-quickstart" -ErrorAction SilentlyContinue  # clean slate when re-running
New-Item -ItemType Directory -Force -Path $VaultRoot, $SkillsRoot | Out-Null

# 2. Preview the plan — writes nothing
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Install.ps1 `
  -RepoRoot $RepoRoot -VaultRoot $VaultRoot -Mode Both `
  -SkillsRoot $SkillsRoot -OmpHome $OmpHome -DshHome $DshHome
```

Expected (abridged): `Mode : Preview`, `PythonOk : True`,
`RequiresApproval : True`, **`Writes : 0`**, and no files appear under
`$VaultRoot`.

The inline `Steps` list is truncated by PowerShell's default formatting.
To see the full plan:

```powershell
$r = & .\install\Install.ps1 -RepoRoot $RepoRoot -VaultRoot $VaultRoot -Mode Both `
      -SkillsRoot $SkillsRoot -OmpHome $OmpHome -DshHome $DshHome
$r.Steps | Format-Table Action, Path -AutoSize
```

Continue with the explicit install step:

```powershell
# 3. Install (your explicit approval = adding -Apply)
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Install.ps1 `
  -RepoRoot $RepoRoot -VaultRoot $VaultRoot -Mode Both `
  -SkillsRoot $SkillsRoot -OmpHome $OmpHome -DshHome $DshHome -Apply
```

Expected: `Mode : Apply`, `Writes : 9`, and an `OwnershipManifest` path
under `<VaultRoot>\.oab\ownership.json`.

```powershell
# 4. Generate the shared skill index (creates Shared-Skills\manifest.json).
#    Seed the skills root with the bundled synthetic example skills; delete
#    them and re-run step 4 when you add your own skills.
Copy-Item -Recurse .\examples\demo-vault\skills\* $SkillsRoot\
python skills\tools\build_index.py --skills-root $SkillsRoot `
  --index-out "$VaultRoot\skills-index\shared-skills-index\SKILL.md" `
  --manifest-out "$VaultRoot\Shared-Skills\manifest.json"
```

Expected: `{"skills": 3, "index": ..., "manifest": ...}`.

```powershell
# 5. Provide the MCP registry manifest (template shape; edit for real servers)
New-Item -ItemType Directory -Force -Path "$VaultRoot\MCP-Servers" | Out-Null
Copy-Item .\mcp\mcp-manifest.example.json "$VaultRoot\MCP-Servers\manifest.json"
```

The template contains placeholder endpoints only — no credentials. The
validator checks its shape, not its contents; replace the placeholders
before pointing any agent at it (see [MCP registry](mcp-registry.md)).

```powershell
# 6. Verify — both manifests must exist by now
python skills\tools\verify_workspace.py --vault-root $VaultRoot `
  --skills-root $SkillsRoot `
  --skills-manifest "$VaultRoot\Shared-Skills\manifest.json" `
  --mcp-manifest "$VaultRoot\MCP-Servers\manifest.json"
```

Expected: `"notes": 5`, `"skillEntriesVerified": 3`,
`"mcpRecords": 3`, `"problems": []`, **`"ok": true`**.

To try the full cross-agent handover next, follow the synthetic
[walkthrough](../examples/handoff-walkthrough.md).

## Installer behaviour details

- **Modes:** `OMP`, `DSH`, or `Both` (default). `<SKILLS_ROOT>` is
  detection-only — no skill is installed or registered by the installer.
- Agent home resolution: `-OmpHome` / `-DshHome` beat `OMP_HOME` / `DSH_HOME`
  which beat the defaults (`<USERPROFILE>\.omp`, `<USERPROFILE>\.dsh`).
- `-RepoRoot` must be an absolute path without `.`/`..` segments — use
  `(Get-Location).Path`, not `.`.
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

## Manual setup (no installer)

1. Copy the folders you need from `vault-template/` into your vault
   (`Memory/`, `Workflows/`, `Sessions/`, `Documentation/`, `Agent-Configs/`).
2. Copy `bridge/session_bridge.py` into `<vault>\Sessions\` — or keep it in
   this repository and always pass `--root <vault>\Sessions` together with
   `--vault-root <vault>` (see [Session Bridge](session-bridge.md)).
3. Generate the skill index (step 4 above).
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
- Something not working: [Troubleshooting](troubleshooting.md).
- Remove everything again: [Uninstall](uninstall.md).
