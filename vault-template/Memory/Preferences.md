# Workspace preferences

- Author: <your-name-or-agent>
- Date: <YYYY-MM-DD>
- Status: Approved boundaries

The workspace root is an Obsidian-compatible Markdown vault. Plain Markdown files only; no plugin integration is required or implied. Treat vault content as potentially synced: keep credentials, private transcripts, raw logs, recovery archives and binaries outside the vault.

Executables that need a normal user token live outside the vault (some agents run workspace binaries at reduced integrity). The vault holds notes, manifests and reviewed checkpoints only. The canonical shared-skills root also stays outside the vault; do not copy or mirror skill bodies into it.

Retrieve through the [index](Index.md) and the relevant page only. Record decisions and checkpoints with an author, date, status and evidence. Separate observed results from plans and untested claims. Use relative links. Do not include raw logs, credentials, private absolute paths, URLs with query tokens or raw backups.

Keep recovery artifacts (snapshots, restores, installer media) in a private directory outside the vault. Preview first; live maintenance needs separate operator approval. Prefer one reversible change at a time, with verification before the next change.
