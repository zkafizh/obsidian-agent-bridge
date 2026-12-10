# MCP registry

The vault records *which* MCP servers each agent may use, as plain JSON
templates — never credentials, tokens, or private endpoints.

## Files

| File | Purpose |
| --- | --- |
| `mcp/mcp-manifest.example.json` | Registry schema example: server name, transport, per-agent status, restore disposition |
| `mcp/templates/omp-mcp.example.json` | OMP-style `mcpServers` block (command/args or URL) |
| `mcp/templates/dsh-cordis.example.yml` | DSH profile `mcp-servers` fragment with `enabled` flags |

Copy the placeholders (`<TOOLS_ROOT>`, `<HOME>`, `https://example.invalid`)
with your own values. Keep real endpoints and any secrets in the agent's
own configuration or environment — the validator actively rejects
credential-shaped keys inside manifests.

## Rules

- Register only servers you need. Nothing in this project auto-registers an
  MCP server; the installer is detection-only.
- Per-agent transport differences belong in the registry's `omp`/`dsh`
  sections (see `adapters/omp.md`, `adapters/dsh.md`).
- Changing a server's enabled state in DSH requires exiting the app,
  editing the profile while it is closed, restarting, and opening a
  **new** session; existing sessions keep their creation-time tool list.
  In OMP, prefer per-session selection over editing config mid-session.

## Verify

`verify_workspace.py --mcp-manifest <path>` checks `schemaVersion`,
duplicate names, and credential-shaped fields. See
[Shared skills](shared-skills.md) for the full command.
