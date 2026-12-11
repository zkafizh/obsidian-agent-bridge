# obsidian-agent-bridge

[![CI](https://github.com/zkafizh/obsidian-agent-bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/zkafizh/obsidian-agent-bridge/actions/workflows/ci.yml)
[![v0.1.0](https://img.shields.io/github/v/release/zkafizh/obsidian-agent-bridge)](https://github.com/zkafizh/obsidian-agent-bridge/releases/tag/v0.1.0)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A local-first shared workspace and cross-agent handoff toolkit for AI coding
agents. One Obsidian-compatible Markdown vault holds reviewed memory and
checkpoints; each agent keeps its own native config, sessions and credentials.

This project is an independent integration. It is not affiliated with,
endorsed by, or supported by Obsidian, DeepSeek, or Oh My Pi.

## The problem

Two coding agents on one machine each have their own session store, memory
format, and skill registry. Moving work between them usually means either
copying raw conversation logs (which leak private context) or re-explaining
everything by hand. This toolkit gives both agents one shared Markdown vault
with an index-first reading convention, a reviewed-checkpoint handover
protocol, a single skill index, and credential-free configuration templates —
without either agent ever opening the other's session store.

## What is implemented

- **Session Bridge** (`bridge/session_bridge.py`) — reviewed checkpoints as
  immutable JSON: `save`, `list`, `resume`, `export`. Reviewed-gated writes,
  secret-pattern rejection, path containment, crash-safe atomic publication,
  concurrent-save safe. Stdlib-only Python.
- **Shared memory** — vault template with an index-first, selective-read
  convention (`vault-template/`).
- **Shared skills** — one canonical skills root, a generated lightweight
  index, on-demand body loading (`skills/tools/build_index.py`,
  `verify_workspace.py`).
- **MCP registry** — credential-free manifest templates with separate
  per-agent transports (`mcp/`).
- **Adapters** — thin OMP and DSH contracts (`adapters/`); the core never
  rewrites an agent's configuration.
- **Installer and uninstaller** — plan-first dry-run, hash-verified backups,
  ownership manifest, rollback on failure, transactional uninstall
  (`install/`).
- **Backup and restore** — SHA-256 configuration snapshots, atomic
  publication, isolated restore staging, fail-closed quiescence gates
  (`recovery/`).

What this is **not**: no Obsidian plugin, no automatic native session
synchronization, no autonomous orchestration, no GUI, no daemon, no
watcher, no database, no telemetry. Checkpoint handovers are explicit and
human-reviewed; a checkpoint never authorizes actions on its own.

## Architecture

```mermaid
flowchart LR
  subgraph Agents["Agents (independent)"]
    A1["Agent A<br/>(native sessions stay private)"]
    A2["Agent B<br/>(native sessions stay private)"]
  end
  subgraph Vault["Shared vault (plain Markdown)"]
    M["Memory/index notes"]
    S["Sessions/checkpoints + transcripts"]
    SK["skills-index (generated)"]
    R["manifests (skills, MCP)"]
  end
  Tools["Toolkit<br/>Session Bridge - build_index<br/>verify_workspace - installer - backup"]
  A1 -->|"reviewed checkpoint JSON"| Tools
  Tools --> S
  A2 -->|"read one checkpoint"| Tools
  A1 & A2 --> M
  A1 & A2 --> SK
  A1 & A2 --> R
```

Everything under the vault is plain Markdown or JSON. The toolkit runs as
ordinary commands; nothing runs in the background.

## Requirements

- Windows (Windows-first; see compatibility for what is actually tested).
- Python 3.10+ on PATH as `python` (not the Microsoft Store stub).
- Windows PowerShell 5.1 or PowerShell 7.
- `git` (to clone).
- Optionally OMP and/or DSH installed — never installed by this project.

## Quick start

From a fresh PowerShell window — synthetic data only, writes to `%TEMP%`:

```powershell
git clone https://github.com/zkafizh/obsidian-agent-bridge.git
cd obsidian-agent-bridge

$RepoRoot   = (Get-Location).Path
$VaultRoot  = "$env:TEMP\oab-quickstart\vault"
$SkillsRoot = "$env:TEMP\oab-quickstart\skills"
Remove-Item -Recurse -Force "$env:TEMP\oab-quickstart" -ErrorAction SilentlyContinue  # clean slate when re-running
New-Item -ItemType Directory -Force -Path $VaultRoot, $SkillsRoot | Out-Null

# Preview the plan (writes nothing; expect "Writes : 0")
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Install.ps1 `
  -RepoRoot $RepoRoot -VaultRoot $VaultRoot -Mode Both `
  -SkillsRoot $SkillsRoot -OmpHome "$env:USERPROFILE\.omp" -DshHome "$env:USERPROFILE\.dsh"

# Install (your explicit approval = adding -Apply; expect "Writes : 9")
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Install.ps1 `
  -RepoRoot $RepoRoot -VaultRoot $VaultRoot -Mode Both `
  -SkillsRoot $SkillsRoot -OmpHome "$env:USERPROFILE\.omp" -DshHome "$env:USERPROFILE\.dsh" -Apply

# Create both manifests, then verify (expect "ok": true)
Copy-Item -Recurse .\examples\demo-vault\skills\* $SkillsRoot\
python skills\tools\build_index.py --skills-root $SkillsRoot `
  --index-out "$VaultRoot\skills-index\shared-skills-index\SKILL.md" `
  --manifest-out "$VaultRoot\Shared-Skills\manifest.json"
New-Item -ItemType Directory -Force -Path "$VaultRoot\MCP-Servers" | Out-Null
Copy-Item .\mcp\mcp-manifest.example.json "$VaultRoot\MCP-Servers\manifest.json"
python skills\tools\verify_workspace.py --vault-root $VaultRoot `
  --skills-root $SkillsRoot `
  --skills-manifest "$VaultRoot\Shared-Skills\manifest.json" `
  --mcp-manifest "$VaultRoot\MCP-Servers\manifest.json"
```

Every step above, with expected output and the full plan view, is in
[documentation/installation.md](documentation/installation.md). Manual
setup without the installer is documented there too.

## Cross-agent handover example

A handover is an explicit, reviewed checkpoint — not a session sync:

```mermaid
sequenceDiagram
  participant A as Agent A (sender)
  participant B as Vault
  participant C as Agent B (receiver)
  A->>A: finish a milestone, review the summary
  A->>B: session_bridge save --reviewed --input outside-vault.json
  B-->>A: checkpoint_id (immutable JSON file)
  C->>B: session_bridge list --project "My project"
  C->>B: session_bridge resume --latest --project "My project"
  C->>C: confirm project + working directory, do first pending step only
```

The receiving agent gets a summary and a next action — never the sender's
raw conversation. Reproduce it end to end with the synthetic demo:

```powershell
python examples\demo-vault\Sessions\session_bridge.py list --project "Demo project"
python examples\demo-vault\Sessions\session_bridge.py resume --latest --project "Demo project"
```

Full walkthrough (index generation, skill discovery, save, list, resume,
validation): [examples/handoff-walkthrough.md](examples/handoff-walkthrough.md).

## Shared memory and skill discovery

Agents read `Memory/Index.md` first and open only the linked note they
need. Skills live in one canonical root; `skills/tools/build_index.py`
generates a one-line-per-skill index so agents register a single small
file instead of dozens of skill bodies. Bodies load on demand; symlinked
skills resolve in place. See
[documentation/shared-skills.md](documentation/shared-skills.md).

## Backup, recovery, uninstall

```powershell
# Preview (read-only), then a verified snapshot:
powershell -NoProfile -ExecutionPolicy Bypass -File .\recovery\Backup-Vault.ps1 `
  -VaultRoot <VAULT_ROOT> -BackupRoot <BACKUP_ROOT> `
  -AgentHome <AGENT_HOME> -Agent OMP -SnapshotId my-snapshot
# Apply requires -Apply -ConfirmQuiescent (agents closed).

# Uninstall preview, then apply (user files are preserved):
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Uninstall.ps1 -VaultRoot <VAULT_ROOT>
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Uninstall.ps1 -VaultRoot <VAULT_ROOT> -Apply
```

Details: [documentation/backup-restore.md](documentation/backup-restore.md),
[documentation/uninstall.md](documentation/uninstall.md).

## Compatibility

| Surface | Actually verified | Notes |
| --- | --- | --- |
| Session Bridge, index/validator tools | Windows, Python 3.12.10 locally; Python 3.10 / 3.12 / 3.13 on GitHub-hosted Windows runners | Stdlib only |
| Installer / uninstaller / backup / restore | Windows PowerShell 5.1.26100, pwsh 7.7.0 locally; PS 5.1 and PS 7 jobs green on runners | Fixture-tested, synthetic data |
| Test suite | **101 tests**: 99 pass + 2 host-capability skips locally; 100 pass + 1 skip in each full-suite CI job (65-test fixture subset in each PowerShell job) | Skip counts differ by host; see compatibility notes |
| GitHub Actions | **5/5 jobs green** on the release commit ([run 48647415169](https://github.com/zkafizh/obsidian-agent-bridge/actions/runs/48647415169)) | windows-latest |
| Linux / macOS | — | Not verified; Windows-first release |
| OMP / DSH adapters | Dated observations only | Pointer-only integration; pin your own versions |

Details: [documentation/compatibility.md](documentation/compatibility.md).

## Security model and limitations

- Metadata (journals, ownership manifests, snapshots) is validated and
  contained to caller-authorized roots before any mutation; preview
  commands write nothing; install, uninstall and backup share one
  vault-scoped lock.
- **Checkpoints are not authenticated**: an ID binds timestamp, agent and a
  random UUID, not content. Anyone who can write the checkpoints directory
  can alter it. Directory permissions and human review are the control.
- Crash recovery is journal-based; power-loss durability beyond a
  same-volume rename is not claimed.
- The scanner in `tools/scan_gate.py` is a hygiene gate, not a complete
  secret scanner.

Full policy: [SECURITY.md](SECURITY.md); public threat model:
[documentation/security.md](documentation/security.md).

## Documentation

- **[Install and quick start](documentation/installation.md)** — full
  copy-paste walkthrough with expected output.
- **[Documentation index](documentation/index.md)** — configuration,
  Session Bridge commands, skills, MCP registry, backup and uninstall,
  compatibility, and security.
- **[Troubleshooting](documentation/troubleshooting.md)** — symptom-by-symptom fixes.
- **[Release v0.1.0](https://github.com/zkafizh/obsidian-agent-bridge/releases/tag/v0.1.0)**
  and the [changelog](CHANGELOG.md).

## Contributing and license

Contributions welcome under the rules in
[CONTRIBUTING.md](CONTRIBUTING.md). This repository's own code and
documentation are MIT-licensed ([LICENSE](LICENSE)); v0.1.0 contains no
third-party code — see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
