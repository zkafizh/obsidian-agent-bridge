# Agent handover

- Author: <your-name-or-agent>
- Date: <YYYY-MM-DD>
- Status: <unverified | verified in this direction>

Start at the [memory index](../Memory/Index.md). Open only the linked page relevant to the handover. Pass a short summary with the author, date, status, sanitized evidence and next gate. Leave out raw logs, transcripts, secrets and private absolute paths. Do not load native history or use another memory system to transfer or replay a handover.

Open the vault as a workspace in the sending agent, or start the receiving agent with the vault as its working directory. Both agents may read the root `AGENTS.md` for workspace-scoped instructions. Their native memory and session stores remain separate; this procedure moves reviewed text only.

## Agent A to Agent B

1. Have A generate a fresh synthetic nonce and write a timestamped challenge in a note linked from the memory index. Do not give the nonce to B in its prompt.
2. Give a fresh B session only the index location and the handover task. Have it open the linked challenge and report the exact nonce and the source path.
3. Have the operator compare challenge and receipt. Mark this direction verified only if the receiver independently read the correct page and returned the exact, unused nonce. Record mismatches or missing receipts without marking a pass.

## Agent B to Agent A

1. Have B write a fresh synthetic nonce in a note linked from the index. Do not give the nonce to A in its prompt.
2. Give a fresh A session only the index location and the handover task. Have it open the linked challenge and report the exact nonce and source path.
3. Verify the reverse direction independently. A receipt from one direction says nothing about the other. Use no real data.

This pilot tests selective reading and a sanitized write-back. It does not validate cloud sync, native memory, or recovery procedures.
