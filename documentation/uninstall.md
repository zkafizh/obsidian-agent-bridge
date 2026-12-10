# Safe uninstall

```powershell
# Preview (read-only): owned, removable, modified counts.
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Uninstall.ps1 -VaultRoot <VAULT_ROOT>

# Apply:
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Uninstall.ps1 -VaultRoot <VAULT_ROOT> -Apply

# Optionally also restore pre-install user files from recorded backups:
powershell -NoProfile -ExecutionPolicy Bypass -File .\install\Uninstall.ps1 `
  -VaultRoot <VAULT_ROOT> -Apply -RestoreBackups
```

## What is removed — and what never is

- Only files listed in `<VAULT_ROOT>\.oab\ownership.json` **whose current
  SHA-256 still matches** the recorded hash are deleted.
- Files you modified after installation are reported as `Modified` and
  **preserved**.
- User-created memory, checkpoints, transcripts, skills, projects and
  anything else the installer never created are always preserved.
- Metadata paths are vault-relative and containment-checked: absolute
  paths, dot segments and duplicates in an edited manifest are rejected
  before anything is touched. Hashes never authorize a path.

## Crash safety

Deletion and backup-restoration are staged: hash-verified copies of every
file about to be deleted or overwritten are written and journaled first.
If the process dies mid-way, the next `-Apply` restores the staged copies
before continuing (all-or-nothing). A tampered journal fails closed.

## After uninstall

`.oab/` (ownership manifest, lock, journals) is removed once empty. The
`.oab-backup/` folder with pre-install backups remains until you delete it
manually — it is the record of what your files looked like before the
install.
