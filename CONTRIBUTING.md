# Contributing

Thanks for helping. Keep changes small, boring and testable.

## Ground rules

- Windows-first for v0.1.0; Python standard library and Windows PowerShell
  5.1 are the baseline. No new runtime dependencies without a strong reason.
- Never add a background service, watcher, daemon or database.
- Never rewrite an agent's complete configuration file, register MCP servers
  automatically, or touch native session stores.
- Third-party code (skills, plugins, MCP binaries) is not redistributed here.
  If you propose including any, record its license first.

## Development

```powershell
python -m unittest discover -s tests -t .     # full suite (101 tests)
python -m unittest tests.test_suite_integrity  # exact test inventory guard
python tools/scan_gate.py                      # release hygiene gate
python tools/release_export.py --out ..\oab-release   # staged release tree
```

Adding, renaming or removing a test requires a deliberate edit of
`tests/expected-tests.txt` (the exact test-ID inventory); CI fails on any
mismatch between that file and actual discovery.

PowerShell scripts must parse under Windows PowerShell 5.1; run the fixture
suites (`tests/phase3`, `tests/phase4`, `tests/phase41`, `tests/phase42`) on Windows.

## Tests

- New behaviour needs a test that fails before the change and passes after.
- Use disposable temporary directories only. Never run tests against a live
  agent installation, real vault, or real credentials.
- Honest skips only: skip with a reason (for example, symlink creation needs
  a privilege this host does not grant). Do not silently pass.

## Pull requests

Describe the problem, the change, and the exact commands you ran with their
results. Keep commit messages factual. Do not include secrets, personal
paths, session identifiers, or machine-specific hashes in code or docs.

## License

Contributions are accepted under the MIT license in `LICENSE`. By submitting,
you confirm you own the code or have permission to license it that way.
