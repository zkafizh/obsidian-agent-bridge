# Changelog

All notable changes to this project. Format loosely follows Keep a Changelog;
versioning is SemVer.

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

### Security

- Journaled transactional replacement with crash recovery; stale-lock
  takeover only after 60s and an exclusive-open proof.
- Metadata path containment: journal, ownership and snapshot paths are
  relative to caller-authorized roots; absolute paths, dot segments and
  reparse points are rejected before any mutation.
- Preview commands perform no persistent writes, including when recovery
  journals exist; recovery runs only under explicit `-Apply`.
- Failed reinstall preserves the previous ownership manifest; uninstall is
  transactional and recoverable.
- Canonical vault-scoped operation lock (v0.1.0 Phase 4.2): install,
  uninstall and backup serialize on one lock file, so no operation can
  bypass another regardless of custom backup roots.
- Explicit vault containment (Phase 4.2): a custom sessions root requires
  `--vault-root`/`OAB_VAULT_ROOT`; only the bridge's own physical location
  in `Sessions/` is trusted without a flag. Ambiguous vault roots fail
  closed for `save`/`export`.
- Exact test inventory (Phase 4.2): CI fails if any registered test
  disappears, is renamed, or appears unregistered.

### Known limitations

- Checkpoint content is not authenticated (no signing); see `SECURITY.md`.
- Power-loss atomicity beyond same-volume rename plus the transaction journal
  is not claimed.
- POSIX paths are untested; Windows-first release.

## [0.0.0] — internal

- Phase 1–4 audits, staging implementation and remediation (not released).
