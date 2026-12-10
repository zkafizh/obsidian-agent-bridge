# Third-party notices

## v0.1.0 contains no third-party code

This release ships only original project code (MIT, see `LICENSE`) and
synthetic examples. In particular, it contains **none** of the following,
which exist in the author's personal setup and were deliberately excluded
after the Phase 1 licensing audit:

- The 49 personal shared skills (mixed or absent licenses; one CC-BY-SA-4.0
  share-alike skill that cannot be bundled under MIT; thirteen pinned from
  an upstream skills repository without an in-tree license).
- OMP/DSH plugin packages and vendor bundles (DeepSeek Harness bundled
  packages are vendor code and are never redistributed here).
- MCP server binaries or implementations (e.g. `rust-blender-mcp`,
  Apache-2.0 upstream — referenced in templates by name only; install it
  from its upstream source under its own license).
- Personal memory notes, checkpoints, transcripts, configuration values,
  installer media, or recovery archives.

The three skills under `examples/demo-vault/skills/` are original synthetic
demonstrations written for this repository (MIT, `license: MIT` frontmatter).

## If you add third-party components

1. Record name, version/commit, source URL and SPDX license id.
2. Keep the component's LICENSE/NOTICE files with your registry entry.
3. Confirm the license permits redistribution in this repository's context;
   share-alike and no-redistribution terms need separate handling.
4. Never commit credentials, tokens, or private configuration values —
   templates reference environment variables and placeholders only.
