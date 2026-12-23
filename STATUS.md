# Status

Last changed 23 December 2026.

## What works

Everything the brief asks for has been built and is checked by `./accept`:

- **Engine.** Deterministic world, journal and checkpoints, accounts, reconnecting, forgiving parser, NPCs with
  routines, needs, memory and regard, quests, live reload, browser and terminal clients, metrics, admin view.
- **Creation tools.** Drafts, forms, preview, diff, private playtests, publishing, history, undo, conflicts, roles by area.
- **The Long Ebb.** 72 rooms, 30 NPCs, 63 items, 10 quests, 27 quest endings, six interacting systems.
- **Dead Air.** One night at a radio station, five endings.
- **Cairnhold.** A small fantasy RPG, added after the brief: 98 rooms, 31 townsfolk, 26 kinds of creature, 25
  quests with 50 endings, ten kinds of repeated work, four factions to join, gear, a ring where players may fight each other, nine skills
  with 63 perks, six spells, stealth, gathering, making, binding, brewing and shops.
  Six pasts to choose from, each with a story of its own, four creatures that take a party, and two contests between factions that open roads.
  Players can form parties, and guilds that keep a bank and work towards projects, trade, write and send parcels, and rent rooms, a locker or a stall.
- **Playing together.** One password for several characters, groups, quest steps that a party shares, mail, trades that both
  sides confirm, and property. The engine has them for any game that asks. Designed for dozens of players at once.
- **Installing it.** One line installs Inkwold without its source. `inkwold init` and `inkwold clone` make worlds in folders of
  their own, which `inkwold serve` finds by name. The installers have been run on Windows and on Linux, and not on a Mac.
- **Documentation.** Guides for players, builders, developers and operators, whose examples run as tests.

## What's next

To publish: push to `haxys/inkwold` on GitHub, and then push a version tag, which makes the release that the README installs from.
The two GitHub workflows have never run.

Whether Cairnhold is worth an evening, and a second character, is for its owner to say.

Five testers played it on 22 December 2026: a newcomer on a phone, a blind builder, a story lover, a craftsman and
a min-maxer. What they found and could be confirmed has been fixed, but none of them has played the fixes. They
also asked for a reason to start again and for fights in the ring that can be read, and both have since been added.

The whole of the code was then refactored: the engine, the browser client, the three games, and how a game
reaches the engine. Nothing players see was meant to change, and that was checked against the code from before:
its recordings replay to the same end, and saves it left behind wake up the same. Two old faults came to light
and were fixed: a mistyped action such as *rign bell* now gets a suggestion, and a memory in The Long Ebb whose title has
*that* in it can be asked for by name. The version stays below 1.0.0 until its owner says otherwise.

After that the engine was made ready for a bigger multiplayer game. It is described in decisions 19 and 20. Saves from
before open and are brought up to date. Left for when a world is opened to strangers: ignoring and reporting people, getting back in
after losing a password, automatic backups, and encrypted terminals.

Then characters could be deleted, guilds got a bank, and Cairnhold got three new regions (Lorn Mere, the Under-Road and the High
Moor) and four factions. Every new ending is reached by a test, and the new fights were measured against two kinds of fighter,
but no person has played any of it yet.

After those came the reasons to play again and to play together: pasts, devotion, readable bouts, fights for a party, guild projects and contests
between factions. Decisions 22 and 23 say why they work as they do. The great creatures were measured with parties of simulated players: the number of people
that each one asks for wins at least three times in four, and someone alone usually loses. No person has played these either, and nobody knows yet how long a guild takes over a project.

Before that, a playtest found three seconds too short to read and answer a blow. It is six now, or ten for whoever asks. A
minute on Cairnhold's clock is four seconds, so a day there lasts 96 minutes. Potions, creatures' returns and shop deliveries keep
the pace they had in real time, and a shopkeeper can be woken at night.

Nothing the brief asks for is outstanding. Two rounds of five fresh reviewers (a player, a builder, a developer,
a security tester and an architect) used the running system on 22 December 2026. What they found and could be
confirmed has been fixed. The breaks that the last architect planted unnoticed now each fail a test. Nobody
has reviewed the fixes to the second round but their author. Good next steps would be:

- Money for NPCs, so that a town can be made poor.
- An optional language-model adapter for small talk. Decision 12 says why there is none.

## Known limits

- NPCs have no money of their own. In The Long Ebb shops never run out of it. See decision 10.
- Someone who joins without a password and clears their browser loses that character.
- One world uses one processor core. A hundred people in one room is where it will slow first.
- Terminal connections are not encrypted.
- Python code in a game can still change the world while a screen is drawn, if it sets out to. Content can't.
- Everything is in English, and the parser understands only English.
- The client's JavaScript is covered by browser tests but is not type-checked.
