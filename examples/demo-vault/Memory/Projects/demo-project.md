# Demo project (synthetic)

- Author: demo
- Date: 2026-12-10
- Status: Synthetic demonstration only; no real data

This project note exists so the handoff walkthrough has a realistic target.
The task: verify the three demo skills against synthetic samples, then hand
the result to a second agent through a reviewed checkpoint.

## State

- [x] Demo vault assembled from `vault-template/` plus three original skills
- [ ] Run the extraction script on the synthetic notes below
- [ ] Save a reviewed checkpoint and resume it in a fresh session

## Synthetic samples

Meeting notes (`Memory/Projects/demo-notes.txt` content, inline for the demo):

```text
- [ ] Ada: draft the demo summary (by 2026-12-15)
- [ ] Ben: verify the empty-input case (by 2026-12-16)
```

Example JSON record: `{"title": "Demo record", "status": "reviewed", "next_step": "Verify the empty-input case"}`.
