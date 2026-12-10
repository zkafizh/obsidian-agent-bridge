# Portable backup and recovery (Phase 3)

Implemented: `Recovery.Common.ps1`, `Backup-Vault.ps1`, `Restore-Vault.ps1`
(PowerShell 5.1+). The design carries over the verified live principles —
strict path validation, reparse-point rejection, CreateNew-only writes,
hash-verify-after-copy, preview-by-default, fail-closed gates — in portable
form where every root is an explicit parameter.

Nothing here touches a live environment; all tests use disposable fixtures.
This repository contains no live backup scripts or maintenance records.

## Default portable scope (configuration backup)

- **Copied** (hash-verified): vault `AGENTS.md`, memory index/preferences,
  handover workflow, Session Bridge README, skills/MCP manifests, plugin
  registries — anything present, under `vault/` in the snapshot.
- **Fingerprinted only** (SHA-256 + size, bytes never copied): OMP
  `agent/mcp.json`, `agent/config.yml`, `agent/lsp.json`, `agent/models.yml`;
  DSH `profiles/<desktop|web>/{package.json,cordis.yml,cordis.patch.yml}`.
- **Excluded by design**: native session stores, SQLite databases (any
  `*.db` aborts the plan), credential-shaped filenames, caches, logs.
  A future sensitive-backup mode needs separate design + authorization.

## Guarantees and gates

- Atomic publication: staging in `.partial-<guid>`, `Directory.Move` on
  success; partials are deleted on failure. Existing snapshots are never
  overwritten.
- Integrity: `snapshot.json` (schemaVersion 1) records per-file SHA-256;
  restore re-verifies every payload before staging a byte.
- Restore is an isolated **stage** only (`restore-plan.json` records
  `RequiresExplicitCutover: true`); it never writes to a vault/agent home.
- Quiescence: `-Apply` needs `-ConfirmQuiescent` and refuses while an OMP/
  DSH process runs. `-FixtureMode` exists solely so fixture tests
  can run on a host where an agent session is (deliberately) alive; the
  default remains fail-closed.
- Locked inputs block the preview/apply list; SQLite sidecars
  (`-wal/-shm/-journal`) and reparse points abort fail-closed.
- Concurrency: a CreateNew lock file serializes operations per root; a
  crashed holder's orphan lock is taken over only after 60 seconds and only
  after an exclusive-open proof.
- Preview everywhere is read-only: no lock file, no directory, no recovery.
  Journal recovery runs only under explicit `-Apply`, against the caller's
  authorized roots.
- Uninstall stages hash-verified copies of everything it will delete or
  overwrite, journals the plan, then applies it. A crash is recovered on the
  next `-Apply`; a tampered journal fails closed.

## Pending maintenance findings (live setup, recorded — not fixed here)

1. **DSH Clean backup scope mismatch.** The live `Backup-Agents.ps1` reads DSH
   payloads from the legacy default home (`%USERPROFILE%\.dsh`), while the
   isolated DSH Clean profile lives under
   `<LOCALAPPDATA>\dsh-isolated`. The portable scripts take
   `-AgentHome` explicitly and never assume the default home, so the
   mismatch is not inherited.
2. **OMP WAL/SHM blockers.** While OMP runs, its SQLite databases carry
   `-wal`/`-shm` sidecars. The portable default scope excludes databases
   entirely; any future database backup must refuse sidecars and require a
   verified offline snapshot (as the live design already does).
3. **Unsigned scripts.** Live recovery scripts are unsigned; this toolkit
   uses process-scoped `-ExecutionPolicy Bypass` in documented commands
   and never changes persistent policy. Signing is out of scope for v0.1.0.

Pin the agent versions you actually test; do not rely on historical observations.
