# 12. No language model in dialogue

**Why it came up.** NPCs could answer freely with one. It would add a credential, a cost and a delay, and the world could no longer be replayed.

**Decision.** All dialogue is written. People also answer about what they remember, believe and need, using their real state.

**What follows.** Conversations stay within what was written. An adapter could be added as an `add_answerer` hook. Its answers would have to be recorded as inputs.
