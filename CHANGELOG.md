# Changelog

All notable changes to this project. Format loosely follows Keep a Changelog;
versioning is SemVer.

## [Unreleased]

Documentation and onboarding improvements (no runtime changes):

- Quick start rewritten as a copy-paste walkthrough: clone command, workspace
  variables, preview → apply → index → MCP manifest → verify, with expected
  output for every step. The previous example used `-RepoRoot .`, which the
  installer rejects (dot segment), and verified before the manifests existed.
- Full plan view documented (`$r.Steps | Format-Table Action, Path`) —
  PowerShell's default output truncates the inline list.
- Compatibility and README updated with the verified CI results (5/5 jobs
  green on the release commit) and the real suite size (101 tests).
- Issue templates (bug report, feature request) and a pull request template.
- CI status and release badges; direct release link; clearer doc navigation.
- Changelog entries rewritten in user-facing language.

## [0.1.0] — 2026-12-11

First release. Windows-first; see `documentation/compatibility.md` for what
is actually verified.

### Added

- Session Bridge (`bridge/session_bridge.py`): reviewed checkpoints with
  `save`, `list`, `resume`, `export`; immutable no-overwrite publication;
  secret/trace rejection; strict path and size validation.
- Explicit vault-root containment (`--vault-root` / `OAB_VAULT_ROOT`):
  custom sessions roots require an authorized vault root, reviewed input
  files inside the vault are rejected, and ambiguous vault roots fail
  closed for `save`/`export`.
- Shared skill index generator and read-only workspace validator
  (`skills/tools/`).
- Portable vault, instruction, MCP registry and adapter templates.
- Synthetic demo vault with three original MIT example skills and an
  end-to-end handoff walkthrough.
- Windows-first installer (`install/Install.ps1`): plan-first preview with
  zero writes, `-Apply`, idempotent re-runs, hash-verified backups, owned-file
  rollback, and an ownership manifest.
- Safe uninstaller (`install/Uninstall.ps1`): ownership-hash gate, staged
  hash-verified deletion/restoration journal, crash recovery, and preview.
- Portable backup/restore (`recovery/`): configuration-scope snapshots with
  SHA-256 manifests, atomic publication, isolated restore staging, and
  fail-closed quiescence/sidecar gates.
- Release tooling: allowlist scanner (`tools/scan_gate.py`) and allowlist
  release export (`tools/release_export.py`).
- Windows 8.3 short-path portability: paths referenced through short aliases
  (common on CI runners and profiles with spaces) are accepted everywhere,
  with the same containment and lock guarantees.
- Exact test inventory: CI fails if a registered test disappears, is
  renamed, or appears unregistered.

### Security

- Journaled transactional replacement with crash recovery; stale-lock
  takeover only after 60 seconds and only with an exclusive-open proof.
- Metadata path containment: journal, ownership and snapshot paths are
  relative to caller-authorized roots; absolute paths, dot segments and
  reparse points are rejected before any mutation.
- Preview commands perform no persistent writes, including when recovery
  journals exist; recovery runs only under explicit `-Apply`.
- Failed reinstall preserves the previous ownership manifest; uninstall is
  transactional and recoverable.
- One canonical vault-scoped lock: install, uninstall and backup serialize
  on a single lock file, so no operation can bypass another regardless of
  custom backup roots.

### Known limitations

- Checkpoint content is not authenticated (no signing); see `SECURITY.md`.
- Power-loss atomicity beyond same-volume rename plus the transaction journal
  is not claimed.
- POSIX paths are untested; Windows-first release.

## [0.0.0] — pre-release development

Internal development history before the first public release; not published
as a version.
