# Shared skills

One canonical skills root, one generated index, bodies loaded on demand.

## Generate the index

```powershell
python skills\tools\build_index.py `
  --skills-root "<SKILLS_ROOT>" `
  --index-out "<SKILLS_ROOT_INDEX>\shared-skills-index\SKILL.md" `
  --manifest-out "<VAULT_ROOT>\Shared-Skills\manifest.json"
```

The generator:

- requires `<name>/SKILL.md` with frontmatter where `name` equals the
  directory name and `description` is present (fail-closed otherwise);
- hashes every `SKILL.md` (SHA-256) into the manifest, following symlinks
  without copying their targets;
- records sibling resources and license files;
- writes both outputs atomically (temporary file + replace);
- refuses a skills root inside the vault when `--vault-root` is given, and
  refuses links that resolve into the vault — no out-of-tree indexing.

Optional `--triggers <file.json>` maps skill names to curated three-to-six
word trigger phrases; otherwise the first clause of the description is used.

## Discover

Agents register only the index file (a few dozen lines), then read the one
matching `SKILL.md` with their file-read tool and open `references/`,
`scripts/`, or `assets/` relative to it. Bodies are never copied into the
vault or into the index. Linked (symlinked) skills resolve in place.

## Verify

```powershell
python skills\tools\verify_workspace.py --vault-root <VAULT_ROOT> `
  --skills-root <SKILLS_ROOT> `
  --skills-manifest <VAULT_ROOT>\Shared-Skills\manifest.json
```

Checks note layout, re-hashes every `SKILL.md` against the manifest,
confirms listed resources exist, and rejects malformed manifests with a
controlled error (contents omitted).

## Add or remove a skill

1. Add/remove the directory under the canonical root.
2. Re-run `build_index.py`.
3. Re-run `verify_workspace.py`.
4. Do not edit a `SKILL.md` through the index; edit the canonical file.
5. Do not redistribute third-party skills without a verified license —
   see `THIRD-PARTY-NOTICES.md`.
