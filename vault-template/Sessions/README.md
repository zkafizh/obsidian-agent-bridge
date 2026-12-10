# Session Bridge

A checkpoint lets another agent continue from a reviewed summary and next action. It does not load the source conversation as native history, run a command, or synchronize either agent's session store.

## Use from the vault root

```powershell
python .\Sessions\session_bridge.py save --reviewed --input "<path-outside-vault>\reviewed-checkpoint.json"
python .\Sessions\session_bridge.py list --project "My project"
python .\Sessions\session_bridge.py resume --latest --project "My project"
python .\Sessions\session_bridge.py resume EXACT_CHECKPOINT_ID
```

The bridge may also live outside the vault, but a **custom sessions root always needs an explicit vault**: pair `--root <vault>\Sessions` (or `$env:OAB_SESSIONS_ROOT`) with `--vault-root <vault>` (or `$env:OAB_VAULT_ROOT`). When a vault root is given, the sessions root must resolve inside it, and reviewed input files located anywhere inside the vault are rejected. The only flagless case is the trusted layout: running the copy that physically sits in `<vault>\Sessions\session_bridge.py` with no `--root` override, where that directory's parent is treated as the vault. A directory merely *named* `Sessions` elsewhere proves nothing — `save` and `export` fail closed ("vault root is ambiguous") until you pass `--vault-root`. `list` and `resume` read only and never need a vault root.

Keep review inputs outside the vault, or use `--input -` for UTF-8 JSON on stdin. `list` displays metadata only. `resume` returns one checkpoint without starting an agent, changing directories, or executing its proposed actions. Start a new receiving session in the intended workspace; ask it to read that one checkpoint, confirm the project and working directory, and continue the first pending step only if authorized. Do not treat a checkpoint as authorization.

Save explicitly at a milestone, before a handover, or before closing a session. Each save publishes a new immutable JSON file using same-directory staging and no-overwrite publication. Two agents can save the same project simultaneously. Saved artifacts are under `checkpoints/`; use the exact returned ID rather than editing a prior checkpoint in place. No listener, hook, indexer, provider call or native database access runs in the background.

## Checkpoint input

Capture a short, reviewed summary of the active task rather than a transcript. Replace absolute paths with `vault:/...` or `home:/...`, using the vault or the receiving user's home as the base. Share a `home:/` path only if it is appropriate for this vault. Modified file paths are relative to that project; list references, not file contents. Do not paste raw command output or hidden messages.

```json
{
  "source_agent": "omp",
  "source_session_id": "session-example-id",
  "project": "Synthetic example",
  "working_directory": "vault:/",
  "summary": "The prototype was verified with a sample input.",
  "requirements": ["Keep existing settings"],
  "decisions": ["Reuse the existing workspace"],
  "completed": ["Verify the sample input"],
  "pending": ["Check the empty-input case"],
  "modified_files": ["Sessions/README.md"],
  "errors": [{"error": "The first sample input was empty", "attempts": ["Used the documented sample"]}],
  "next_action": "Verify the empty-input case without changing settings."
}
```

Allowed source agents are `dsh` and `omp` (extend `AGENTS` in `session_bridge.py` for other adapters). Use the actual native session ID, not its path; don't guess an ID. The bridge adds `checkpoint_version`, `checkpoint_id` and a UTC `timestamp`. Keep each checkpoint under 48 KiB. Lists may be empty but should remain present.

## Optional reviewed conversation export

For a deliberate full visible transcript, prepare every reviewed user and assistant text turn, in order, with sensitive content removed. Omit system/developer messages, internal reasoning, tool calls and outputs, attachments, native metadata and private paths. The only input shape is `{"turns":[{"role":"user","text":"..."},{"role":"assistant","text":"..."}]}`. Then run:

```powershell
python .\Sessions\session_bridge.py export EXACT_CHECKPOINT_ID --reviewed --input "<path-outside-vault>\reviewed-turns.json"
```

Exports are written once under `transcripts/`, as fenced Markdown text. They are never included in `list` or `resume`. The bridge rejects common credential and trace patterns as a second line of defense, not a substitute for review. Keep raw transcripts, temporary review inputs with private data, and all credentials out of the vault, including synced copies.

Native agent exports (HTML session exports, session logs) can embed raw context, reasoning and tool payloads. Keep any native export private. Do not automatically copy from a native export or use a share link.

## Native lifecycle scope

Native session resume/continue commands are per-agent operations, not cross-agent interchange. Use explicit checkpoints for handover. No hooks are installed by this toolkit: a hook cannot safely infer which conversation is approved for the vault. Neither app's native storage or config is changed by this bridge.
