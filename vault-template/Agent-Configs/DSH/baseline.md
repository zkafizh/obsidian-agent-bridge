# DSH adapter notes (template)

> Template: replace `<...>` with your machine's values. Version facts below are
> dated observations from the author's setup (DSH 0.2.2-rc.5), not guarantees.

- Launch the isolated profile only through its launcher, which sets `DSH_HOME`
  and `DSH_AGENTS_HOME` for the child process. Do not change `DSH_AGENTS_HOME`
  to make shared skills work; the launcher intentionally isolates it.
- Global instructions: `DSH_HOME/AGENTS.md` is a short pointer to the canonical
  `<HOME>/.agents/AGENTS.md`. Only the profile-root file is read.
- Skills: register only a small pilot set under `customSkillDirs` plus the
  shared index; the canonical bodies stay unregistered and load on demand.
- MCP: servers are declared in the profile's `cordis.patch.yml` under
  `mcp-manager`. In the observed version there is no per-server Settings
  toggle; the native `enabled` field is the control. Changing it requires
  exiting DSH, restarting through the launcher, and opening a **new** session
  (existing sessions keep their creation-time tool list). Never edit the
  profile while DSH is running.
- Sessions stay in DSH's native store; the Session Bridge never reads or writes
  them. Handover = reviewed checkpoint JSON in `<VAULT_ROOT>/Sessions/`.
- Baseline discipline: start from the bundled core only; a profile package
  shadowing a core service is a stop condition. One approved change at a time,
  verified before the next.
