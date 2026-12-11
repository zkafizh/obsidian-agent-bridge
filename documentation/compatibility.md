# Compatibility

Honest status for v0.1.0. "Verified" means executed and covered by the
test suite; "targeted" means configured but not run.

## Verified locally (Windows)

| Surface | Environment |
| --- | --- |
| Session Bridge, `build_index.py`, `verify_workspace.py`, scan/export tools | Windows, Python 3.12.10 |
| Full test suite — **101 collected, 99 passed, 2 skipped** | Windows, Python 3.12.10 |
| Installer, uninstaller, backup, restore | Windows PowerShell 5.1.26100.10248 |
| Same scripts additionally parsed and fixture-run | PowerShell 7.7.0 (`pwsh`) |
| Containment fixtures | Unicode paths, spaces, junctions, junctioned parents, short-path where the volume provides it |

## Verified on GitHub-hosted runners (windows-latest)

Successful run on the release commit:
[actions/runs/48647415169](https://github.com/zkafizh/obsidian-agent-bridge/actions/runs/48647415169)
(5/5 jobs green; a re-run triggered by the `v0.1.0` tag push was also green).

| Job | What ran | Result |
| --- | --- | --- |
| Python 3.10 | Full suite + JSON validation + release scan gate + export/rescan | 101 collected, 100 passed, 1 skipped |
| Python 3.12 | same | 101 collected, 100 passed, 1 skipped |
| Python 3.13 | same | 101 collected, 100 passed, 1 skipped |
| PowerShell 5.1 | Parse all scripts + 65-test fixture subset + inventory guard | 65 collected, 64 passed, 1 skipped; guard 6/6 |
| PowerShell 7 | same | 65 collected, 64 passed, 1 skipped; guard 6/6 |

The jobs do **not** run identical test counts: the three Python jobs run the
whole suite; the two PowerShell jobs run the fixture subset plus the exact
test-inventory guard.

## Targeted but not verified

- **Linux and macOS** — not verified at all; this is a Windows-first
  release. The bridge contains a POSIX publication path (`os.link`) that
  has never been executed on POSIX.
- **PowerShell 7 on non-Windows** — untested.
- **Python versions other than 3.10/3.12/3.13** — not in the matrix.

## Skip behaviour (host capabilities)

Skip counts differ by host, and reasons are printed by the suite in
verbose mode:

- Locally: 2 skips — file-symlink creation needs a privilege this host
  does not grant; the 8.3 short-path probe found no short alias on this
  volume.
- On runners: 1 skip per job. The runner provides whichever capability the
  local host lacks; the suite never changes host security settings to
  avoid a skip.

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
