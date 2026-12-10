# Shared agent resources

Shared by all supported agents on this machine. Read only what the current task needs; do not preload the whole vault.

- Workspace (vault root): `<VAULT_ROOT>`
- Shared memory: start at `<VAULT_ROOT>/Memory/Index.md`, then open only the linked note.
- Session Bridge: `<VAULT_ROOT>/Sessions/README.md`; save or resume reviewed checkpoints only.
- Skills: `<SKILLS_ROOT>/<name>/SKILL.md`; load one skill body when the task needs it. Index: `<SKILLS_INDEX_ROOT>/shared-skills-index/SKILL.md`.
- Manifests: `<VAULT_ROOT>/Shared-Skills/manifest.json`, `<VAULT_ROOT>/MCP-Servers/manifest.json`.
- Keep native config, sessions, credentials and caches isolated. Never paste secrets or raw logs into the vault.
