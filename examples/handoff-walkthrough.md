# Synthetic handover walkthrough

End-to-end demonstration using only synthetic data. Every command is run
from the repository root of **your copy** (clone or copy the repo; do not
run it against a real working vault). Nothing here touches a live agent
environment.

## 0. Prerequisites

- Python 3.10+ on PATH as `python` (verify with `python --version`; on
  Windows, a Microsoft Store stub named `python.exe` is not an interpreter).
- This repository, working directory = repository root.

## 1. Configure the shared workspace (generate the skill index)

```powershell
python skills\tools\build_index.py `
  --skills-root "examples\demo-vault\skills" `
  --index-out "examples\demo-vault\skills-index\shared-skills-index\SKILL.md" `
  --manifest-out "examples\demo-vault\Shared-Skills\manifest.json"
```

Expected: JSON `{"skills": 3, ...}`. The index lists the three demo skills;
bodies stay on demand.

## 2. Discover an example skill

```powershell
Get-Content "examples\demo-vault\skills-index\shared-skills-index\SKILL.md"
```

Pick a line — for example `- example-meeting-notes: turn synthetic
meeting notes into dated` — and open the body it points to
(`skills\example-meeting-notes\SKILL.md`). That is the whole discovery
flow: one small index, one body read, resources resolved beside it.

## 3. Exercise the skill (relative resources)

Create `examples\demo-vault\Memory\Projects\demo-notes.txt` from the
samples in `Memory\Projects\demo-project.md`, then:

```powershell
python "examples\demo-vault\skills\example-meeting-notes\scripts\extract_actions.py" `
  "examples\demo-vault\Memory\Projects\demo-notes.txt"
```

Expected two action items (Ada, Ben).

## 4. Save a reviewed checkpoint (agent A hands off)

Prepare `reviewed-checkpoint.json` **outside** the vault (for example in
`%TEMP%`), based on `bridge/templates/checkpoint.example.json`, with
`project` set to `Demo project` and the demo results in
`completed`/`pending`. Then:

```powershell
python "examples\demo-vault\Sessions\session_bridge.py" save --reviewed `
  --input "$env:TEMP\reviewed-checkpoint.json"
```

Expected: `{"checkpoint_id": "...", "path": "checkpoints/....json"}`.
Without `--reviewed` the bridge refuses to write. The file is immutable;
never edit it in place.

## 5. List available checkpoints (agent B orients itself)

```powershell
python "examples\demo-vault\Sessions\session_bridge.py" list --project "Demo project"
```

Expected: a JSON array with one entry per checkpoint for that project —
`checkpoint_id`, `timestamp`, `project`, `source_agent`,
`source_session_id` (the repository ships one example checkpoint, so you
will see yours plus that one). Metadata only; no content is loaded yet.

## 6. Resume the checkpoint (the actual handover)

Open a **new** session of the receiving agent with the demo vault as its
working directory. Give it only the project name and this instruction:

> Read the latest Session Bridge checkpoint for "Demo project"
> (`Sessions\session_bridge.py resume --latest --project "Demo project"`),
> confirm the working directory, and do only the first pending step.

`resume` prints the checkpoint; it starts nothing and authorizes nothing.
The receiving agent verifies the pending step against the project note
before acting.

## 7. Verify the workspace (read-only)

```powershell
python skills\tools\verify_workspace.py `
  --vault-root "examples\demo-vault" `
  --skills-root "examples\demo-vault\skills" `
  --skills-manifest "examples\demo-vault\Shared-Skills\manifest.json" `
  --mcp-manifest "examples\demo-vault\MCP-Servers\manifest.json"
```

Expected: `"ok": true`, 3 skill entries verified, 0 problems.

## 8. Optional: reviewed transcript export

Prepare visible turns only (`bridge/templates/turns.example.json` shape),
then run `export <CHECKPOINT_ID> --reviewed --input <outside-vault file>`.
The export lands in `Sessions/transcripts/` and never appears in
`list`/`resume` output.

## What this demo proves (and does not)

- Proves: index generation, skill discovery, skill script with relative
  resources, bridge save/list/resume/export, workspace validation — all
  synthetic, all commands verbatim from this repository.
- Does not prove: live OMP/DSH behaviour (see `adapters/`), Obsidian sync,
  or any native session synchronization. There is none by design.
