# 21. A faction is a number and a name, and rules do the rest

**Why it came up.** Cairnhold needed factions: people with a purpose, who remember what a player did for them.

**Decision.** The engine keeps two things for each player: what every faction thinks of them, from -100 to 1000, and which one they belong to. A faction's file says what its ranks are, what each lends, and who its rivals are. Everything else is ordinary content. A door that opens for members is an exit with `when: {member: ...}`, and joining is something said in a conversation. Someone belongs to one faction at a time, so that choosing one means something.

**What follows.** A new faction needs no code. Helping one costs something with its rivals, but crossing it earns nothing from them, or people could please two at once by doing harm. Work is offered to everyone, so whoever changes their mind can earn their way back. Nobody loses a rank because of what other players do.
