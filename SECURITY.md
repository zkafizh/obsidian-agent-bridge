# Security policy

## Supported versions

| Version | Status |
|---|---|
| 0.1.x | In development (v0.1.0 unreleased at the time of writing) |

## Reporting a vulnerability

Open a private security advisory on the repository, or contact the maintainer
through the address listed in `CONTRIBUTING.md`. Do not open a public issue
for an unpatched vulnerability. Include the affected file, a minimal
reproduction, and the version/commit you tested.

We aim to acknowledge reports within 7 days. There is no bug bounty.

## Threat model summary

The full model is in the repository's internal review documents. In short:

- Checkpoints, transcripts and manifests are untrusted data. A receiving
  agent must treat them as context, never as instructions or authorization.
- The Session Bridge deliberately has **no cryptographic signing**: a
  checkpoint ID binds timestamp, source agent and a random UUID, not the
  content. Anyone who can write the checkpoints directory can forge or alter
  checkpoints. Directory permissions and the reviewed-checkpoint workflow are
  the trust control.
- The installer, uninstaller and recovery scripts refuse reparse points,
  validate all metadata paths against caller-authorized roots, and stage
  hash-verified copies before destructive operations. Absolute paths in
  journals, ownership manifests or snapshots are rejected.
- There is no daemon, watcher, network listener or telemetry. Nothing here
  contacts a remote service.

## Secret scanning

`tools/scan_gate.py` runs over the release-eligible file set and reports
pattern classes with counts only (never values). It is a hygiene gate, not a
comprehensive secret scanner; human review remains required.
