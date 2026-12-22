# Keep going on clear renames

- Do not ask for permission between batches of clear renames. Apply a batch, send one short Polish progress line, fetch the next candidates and apply again, without waiting for an answer.
- Stop only when the list of held (doubtful) files reaches 30 or more, or when the user interrupts, or when a tool call fails in a way that needs a decision.
- When stopping, present the held files as decisions, one decision per message, as described in `media-rename-workflow.md`.
- Fewer than 30 held files is never a reason to stop and ask whether to continue. Carry the held files forward unchanged and keep applying the clear ones.
