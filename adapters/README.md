# Agent adapters

An **adapter** is the thin, host-specific contract that lets one agent use the
portable core (Session Bridge, shared memory, skill index, MCP registry)
without the core knowing any agent's internals.

## Contract

Every adapter document states, with placeholders instead of machine values:

1. **Global instructions path** — where the agent reads shared instructions
   (the pointer file pattern in `templates/global-agents.example.md`).
2. **Skill discovery** — canonical root, index registration, and any pilot-set
   limits (see `dsh.md`, `omp.md`).
3. **MCP registration** — config file, transport shapes, and the native
   enable/disable control (templates in `mcp/templates/`).
4. **Session boundary** — explicitly: native stores are private; handover uses
   reviewed checkpoints only.
5. **Recovery boundary** — what may be fingerprinted, what must stay out of
   the vault, and the quiescence rule.

## Rules for adapter authors

- Prefer the agent's native controls (flags, `enabled` fields, discovery
  roots) over proxies, hooks, watchers or background services. None exist in
  this toolkit by design.
- Never read or write another agent's native session store.
- Never store credentials in the vault or in registry templates; reference
  environment variables or the agent's own credential store instead.
- Document **verified** behaviour with date + version evidence, and mark
  everything else unverified. Version observations in `omp.md`/`dsh.md` are
  dated reports from one setup, not compatibility promises.
- Adding an agent: copy `omp.md` or `dsh.md` as the skeleton, fill the five
  contract points, and add its id to `AGENTS` in `bridge/session_bridge.py`.
