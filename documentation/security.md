# Security and threat model

Short version of what this project defends, how, and what it deliberately
does not. Reporting instructions live in [SECURITY.md](../SECURITY.md).

## Assets

- Vault contents: memory notes, reviewed checkpoints and transcripts,
  manifests.
- Agent homes: configurations (may be credential-adjacent) and native
  session stores (out of scope — never touched).
- Recovery roots: snapshots, install backups, transaction journals.
- The release tree itself: must contain no secrets or personal data.

## Trust boundaries

- **Operator** (trusted): runs installs, backups, restores; approves plans.
- **Sending/receiving agents** (semi-trusted): produce and read
  checkpoints. Checkpoint content is **untrusted data** — a receiving agent
  must treat it as context, never as instructions or authorization.
- **Other local processes** (untrusted): may plant links, hold files open,
  or kill operations mid-flight.
- **Supply chain** (untrusted): anything the operator chooses to add.

## Controls

| Threat | Control |
| --- | --- |
| Secrets leak into checkpoints | Reviewed-only writes, secret-pattern rejection, errors that never echo values |
| Malicious or malformed metadata (journals, ownership manifests, snapshots) | Exact schema validation; paths must be relative and contained in caller-authorized roots; absolute paths, dot segments and reparse points rejected before any mutation; hashes select recovery branches but never authorize a path |
| Escape via junctions/symlinked parents | Reparse-point refusal on every path segment, validated before locks or writes |
| Interrupted install/replace/uninstall | Transaction journals with fsync + retained rollback copies; recovery runs only under explicit `-Apply`, never in preview; stale locks taken over only after 60 s with an exclusive-open proof |
| Concurrent operations corrupting state | One canonical vault-scoped lock shared by install, uninstall and backup; fixed lock order (vault → root) |
| Preview mutating state | Preview creates no lock, no directory, no recovery — verified by mtime-map tests |
| Tampered manifests | Ownership hashes gate every deletion (mismatch → preserve); backup payloads re-verified on restore |
| Private data in a release | Allowlist-driven export with set-equality proof plus an independent scanner (`tools/scan_gate.py`) |

## Accepted limitations (read this)

- **No checkpoint authentication.** IDs bind timestamp, agent and a random
  UUID — not content. Anyone with write access to the checkpoints directory
  can forge or alter checkpoints. Directory permissions and human review
  are the control; signing is a possible future feature, not a promise.
- **No power-loss atomicity claim** beyond a same-volume rename plus the
  transaction journal. The retained rollback copy is the recovery path.
- **TOCTOU** between path validation and use remains for a local attacker
  who already has write access to the target tree.
- **The scanner is a hygiene gate**, not a comprehensive secret detector.
- **No remote CI has run** for this repository yet.

## Out of scope by design

No background services, watchers, network listeners or telemetry; no
credential storage; no native session-store access; no agent configuration
rewrites.
