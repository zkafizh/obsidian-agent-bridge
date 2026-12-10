# Adapter integration (implemented Phase 3 mechanisms)

This page records exactly what the portable installer does for each agent.
Phase 3 is **pointer-only**: it installs the vault-side managed files and
detects agent homes. It never rewrites an agent's complete configuration
file, never registers MCP servers, and never touches native session stores.

## OMP

- Detection order: `-OmpHome` > `$env:OMP_HOME` > `<USERPROFILE>\.omp`.
- Managed vault files: the same template set as DSH mode plus
  `Agent-Configs/OMP/recovery.md`; the Session Bridge lands in
  `Sessions/session_bridge.py` with a configurable root.
- Agent-side contract (manual, documented in `adapters/omp.md`): point the
  agent at the vault, keep the canonical global pointer at
  `<HOME>\.agents\AGENTS.md`, select MCP servers per session. The installer
  makes **no** changes under the OMP home in Phase 3.
- Fixture-tested: custom `-OmpHome` detection, OMP-only mode. Live OMP
  compatibility is documented, not
  exercised by the fixture suite.

## DSH

- Detection order: `-DshHome` > `$env:DSH_HOME` > `<USERPROFILE>\.dsh`.
  Custom and isolated profiles are first-class inputs — the portable code
  never assumes a particular layout, and a scope mismatch found in one live
  setup is recorded in `recovery/README.md` as a maintenance finding rather
  than inherited here.
- Managed vault files: template set plus `Agent-Configs/DSH/baseline.md`.
- Agent-side contract (manual, documented in `adapters/dsh.md`): the
  isolated launcher sets `DSH_HOME`/`DSH_AGENTS_HOME` per process; skills
  register as pilot set + shared index; MCP `enabled` flips require exit +
  restart + new session. The installer makes **no** changes under the DSH
  home in Phase 3.
- Fixture-tested: custom `-DshHome` detection, DSH-only mode. Live DSH
  compatibility cites dated observations only.

## Shared rules

- Unsupported or unreadable configuration shapes fail the *plan* step
  safely: detection is read-only and any unexpected layout is reported in
  the plan output instead of being "repaired".
- Existing user vault files that differ from templates are backed up
  (hash-verified copy) before replacement, and the backup path is recorded
  in the ownership manifest for uninstall-restore.
- Rollback: any failure during `-Apply` undoes created files and restores
  replaced files from their backups, then removes `.oab/`.
