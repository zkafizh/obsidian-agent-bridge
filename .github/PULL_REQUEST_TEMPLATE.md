## What and why

<!-- The problem this change solves, and the use case behind it. -->

## Changes

<!-- Files touched and a short description of each. -->

## Checks

- [ ] `python -m unittest discover -s tests -t .` passes (update
      `tests/expected-tests.txt` deliberately if tests were added, renamed,
      or removed)
- [ ] `python -m unittest tests.test_suite_integrity` passes
- [ ] `python tools/scan_gate.py` reports no findings
- [ ] New or changed behaviour has a test that fails before this change
      and passes after it

## Security and privacy

- [ ] No credentials, tokens, personal paths, private checkpoints, or
      session transcripts are included
- [ ] Path/containment invariants preserved (or explicitly justified below)
- [ ] No new dependencies, services, watchers, or background processes

## Compatibility

- [ ] Windows PowerShell 5.1 still parses and runs the touched scripts
      (`pwsh` 7 where available)
- [ ] Python version impact noted, if any
