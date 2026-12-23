# 17. Work that repeats is a pattern, and not a quest

**Why it came up.** Cairnhold needs quests that never run out and don't feel copied. A quest here is a story with stages and endings, and happens once to each player.

**Decision.** Repeated work is a content type of its own, the errand. Someone has it, a goal says what kind of thing it is, and a list says what it might be this time. The engine picks, words it, counts, settles up, and never picks the same thing and number twice running. A game says what else can be counted. Rewards are effects, so the engine doesn't know about money. Making quests repeatable was the other choice, but every ending, hint and condition that asks about a quest would then have to say which time it meant.

**What follows.** A builder can add repeated work in a form, without Python. Errands can't branch or tell a story, and should lead to quests where they need to. A task must be possible for whoever is asked, so tasks have conditions, and Cairnhold's tests do five hundred of them. Work can always be given up at no cost, so that nobody is stuck with it.
