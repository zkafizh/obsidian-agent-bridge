# Compatibility

Honest status for v0.1.0. "Verified" means executed on this machine and
covered by the test suite; "targeted" means configured but not run.

## Verified locally (Windows)

| Surface | Environment |
| --- | --- |
| Session Bridge, `build_index.py`, `verify_workspace.py`, scan/export tools | Windows, Python 3.12.10 |
| Full test suite (95 tests, 2 host-capability skips) | Windows, Python 3.12.10 |
| Installer, uninstaller, backup, restore | Windows PowerShell 5.1.26100.10248 |
| Same scripts additionally parsed and fixture-run | PowerShell 7.7.0 (`pwsh`) |
| Containment fixtures | Unicode paths, spaces, junctions, junctioned parents, short-path where the volume provides it |

## Targeted but not verified here

- **Python 3.10 and 3.13** — in the CI matrix only; never run remotely.
- **GitHub Actions** — the workflow is written and linted locally
  (YAML-validated, action SHAs pinned to upstream commits); remote runs
  start only after the repository is published (Phase 6). No remote CI
  success is claimed.
- **POSIX** — the bridge has a POSIX publication path (`os.link`) but no
  POSIX testing; this is a Windows-first release.
- **PowerShell 7 on non-Windows** — untested.

## Agents

| Agent | Support level |
| --- | --- |
| OMP | Pointer-only integration (global instructions path, skill discovery, per-session MCP selection). Version observations are dated; pin the build you test. See `adapters/omp.md`. |
| DSH | Pointer-only integration (isolated launcher, pilot skills + shared index, `enabled` flag for MCP). Baseline-era observations only. See `adapters/dsh.md`. |

Both agents' native session stores stay independent by design: the bridge
never reads or writes them, and handover happens exclusively through
explicit reviewed checkpoints.

## Behavioural notes

- Custom sessions roots require an explicit vault root
  ([Session Bridge](session-bridge.md)).
- Install, uninstall and backup share one vault-scoped lock.
- Legacy transaction journals (pre-v0.1.0 format) fail closed and must be
  removed manually; they cannot exist in a fresh install.
- Checkpoint content is not authenticated; crash recovery is journal-based
  and does not claim power-loss durability beyond a same-volume rename.
- Two tests skip on hosts without file-symlink privileges or 8.3 short
  names; skip reasons are printed by the suite.
