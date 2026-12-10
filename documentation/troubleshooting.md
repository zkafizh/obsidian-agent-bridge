# Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `python` opens the Microsoft Store | A Store stub is shadowing a real interpreter. Install Python 3.10+ and ensure its directory precedes the stub on PATH; verify with `python --version`. |
| `Vault root is ambiguous: pass --vault-root…` | `save`/`export` with a custom sessions root and no authorized vault. Add `--vault-root <vault>` (or set `OAB_VAULT_ROOT`). Expected fail-closed behaviour, not a bug. |
| `Use stdin or a reviewed .json input file outside the vault…` | The reviewed input file lives inside the vault. Move it outside (or use `--input -`). |
| `Another obsidian-agent-bridge operation holds the lock…` | An install, uninstall or backup is running (or a crashed one is younger than 60 s). Wait for it; orphaned locks are taken over automatically after 60 s with an exclusive-open proof. |
| `Explicit --reviewed is required…` | `save`/`export` without the review gate. Read your input once, then pass `--reviewed`. |
| `possible secret or internal trace…` | The input matches a credential/token pattern. The error never echoes the value — redact the input and retry. Do not bypass the gate. |
| `SQLite sidecars present…` / `An agent process is running…` | Backup `-Apply` while an agent is live. Close the agent (quiesce) and retry; never delete `-wal`/`-shm` files manually. |
| `Journal present but neither the new content nor the rollback copy verifies` | Corrupted interrupted transaction. The tool refuses to guess; restore the file from `.oab-backup/` or re-install. |
| `Destination collision: … is a directory` | A folder exists where a managed file belongs. Move it; the failed install has already rolled back. |
| `skills manifest: not readable JSON` / `digest changed` | Manifest is malformed or a skill body changed since generation. Re-run `build_index.py`, then `verify_workspace.py`. |
| PowerShell refuses to run the scripts | Unsigned scripts under `RemoteSigned`. Use the documented per-process `-ExecutionPolicy Bypass` invocation; do not change the persistent policy. |
| Tests skip with "privilege" or "8.3" reasons | Host capability limits (file symlinks need a privilege; short paths may be disabled on the volume). Junction containment and everything else still run. |

Still stuck? Open an issue with the exact command, the full error text,
and your Windows/Python/PowerShell versions — never paste secrets.
