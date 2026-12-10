# Documentation

Public guides for obsidian-agent-bridge. All commands here match the
v0.1.0 implementation and are exercised by the test suite and the
synthetic walkthrough.

| Guide | Covers |
| --- | --- |
| [Installation and quick start](installation.md) | Prerequisites, plan-first install, manual setup, verification |
| [Configuration](configuration.md) | Environment variables and command-line flags |
| [Session Bridge](session-bridge.md) | `save` / `list` / `resume` / `export`, checkpoint format, vault-root rules |
| [Shared skills](shared-skills.md) | Index generation, discovery, manifest verification |
| [MCP registry](mcp-registry.md) | Credential-free manifests and per-agent templates |
| [Backup and restore](backup-restore.md) | Configuration snapshots, fail-closed gates, isolated staging |
| [Uninstall](uninstall.md) | Ownership manifest, safe removal, preserving user files |
| [Troubleshooting](troubleshooting.md) | Common failures and what they mean |
| [Compatibility](compatibility.md) | What is verified, what is only targeted |
| [Security and threat model](security.md) | Assets, controls, accepted limitations |
| [OMP adapter](../adapters/omp.md) · [DSH adapter](../adapters/dsh.md) · [Integration](../adapters/install-integration.md) | Per-agent contracts (pointer-only) |

Start with the [README](../README.md) for the overview, or jump straight to
the [walkthrough](../examples/handoff-walkthrough.md) for a full synthetic
handover.
