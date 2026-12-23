# 16. The engine has bodies, and the game has fights

**Why it came up.** Cairnhold is a fantasy role-playing game, and needs health, armour, spells and wolves. The engine names no genre.

**Decision.** Something goes in the engine only if a game with no magic or fighting would want it. So the engine has gauges that empty and refill, numbers that worn things and passing help add to, things to wear and hold, work that takes time, and rooms that keep several of a kind of creature. Health, blows, who may be fought and what happens when you fall belong to the game. The engine's parts are tested on a cold beach (`tests/shore`) with a coat, a pair of oars and some gulls.

**What follows.** A number is worked out when it is asked for and never stored, so it can't drift from what is worn. Several loans of one kind don't add up, so nobody stacks ten bowls of stew. A game that never calls `add_gauge` or `allow_wearing` gets no new commands. People can fight each other only in rooms tagged `arena`, and that rule is the game's too.
