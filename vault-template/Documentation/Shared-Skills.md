# Shared skills and index maintenance

- Canonical root: `<SKILLS_ROOT>`
- Index: `<SKILLS_INDEX_ROOT>/shared-skills-index/SKILL.md`

## How discovery works

- Agents read the index first. It lists every canonical skill and points to `<SKILLS_ROOT>/<name>/SKILL.md`.
- Bodies are **not** registered wholesale in agents with a limited skill budget. Read one body with the agent's file-read tool, then open `references/`, `scripts/`, or `assets/` relative to that directory.
- Linked (symlinked) entries resolve in place. Keep the link; do not copy the target.

## Regenerate the index and manifest

```powershell
python skills\tools\build_index.py `
  --skills-root "<SKILLS_ROOT>" `
  --index-out "<SKILLS_INDEX_ROOT>\shared-skills-index\SKILL.md" `
  --manifest-out "<VAULT_ROOT>\Shared-Skills\manifest.json" `
  --canonical-root "<SKILLS_ROOT>"
```

The generator validates frontmatter (`name` must equal the directory name; `description` required), hashes each `SKILL.md` (following links without copying), and records sibling resources and license files. It fails closed on any invalid skill. Trigger phrases default to the first words of the description; pass `--triggers triggers.json` for curated three-to-six-word triggers.

## Add a newly installed skill

1. Put the skill at `<SKILLS_ROOT>/<name>/SKILL.md` (relative resources inside the same directory).
2. Regenerate the index and manifest with the command above.
3. Verify: `python skills\tools\verify_workspace.py --vault-root <VAULT_ROOT> --skills-root <SKILLS_ROOT> --skills-manifest <VAULT_ROOT>\Shared-Skills\manifest.json`
4. Read the new skill's body and one relative resource through the agent read tool.

## Remove or rename a skill

Remove/rename the directory, regenerate, and re-verify. Do not delete a skill that a checkpoint or active task still references.

## Find skills that are not yet indexed

Regeneration is authoritative: anything under the canonical root without a valid `SKILL.md` fails the build. For a quick drift check, compare directory names against the manifest with `verify_workspace.py` (digest mismatches surface missing or changed entries).

## Do not

- Do not register every skill body in an agent whose registration budget is limited; register the index plus a small pilot set if needed.
- Do not copy skill bodies into the vault or into the index.
- Do not edit a `SKILL.md` through the index; edit the canonical file.
- Do not redistribute third-party skills without a verified license (see repository `THIRD-PARTY-NOTICES.md`).
