# OMP adapter notes (template)

> Template: replace `<...>` with your machine's values. Version facts below are
> dated observations from the author's setup, not guarantees.

- Version: pin the OMP build you tested; behaviour varies by release.
- Global instructions: OMP reads `<HOME>/.agents/AGENTS.md` from any workspace.
- Skills: OMP discovers `<SKILLS_ROOT>` directly; the shared index is also
  readable as a skill. A profile with `hide: true` on canonical skills plus the
  index was verified in the author's setup (hidden bodies still resolve by path).
- MCP: registrations live in `<HOME>/.omp/agent/mcp.json` (author's file, not
  shipped). Select servers per session with `omp --only-mcp <name>`, or activate
  a configured server in-session without writing config. Workspace executables
  run at reduced integrity: install MCP server binaries outside the vault.
- Sessions stay in OMP's native store; the Session Bridge never reads or writes
  them. Handover = reviewed checkpoint JSON in `<VAULT_ROOT>/Sessions/`.
- Recovery boundary: back up OMP data only while it is quiescent; refuse SQLite
  WAL/SHM sidecars; fingerprints only for credential-adjacent config.
