# Builder guide

You build from inside the running game. Everything you change is a draft that only you can see until
you publish it. Publishing checks all your drafts together, writes them into the game's content files,
and puts them into the world while people are playing.

You need a role. `builder:lowtown` lets you change one area and `builder:*` all of them. An
administrator gives you one with `admin grant`, or see the [README](../README.md#build-in-it).

With a role for one area, what you make can act only there. It can use any item, but it can't move
people to other areas, act on their people and quests, speak to everyone at once or set a flag on the
whole world. A way out to another area needs a way back first, made by someone who may build there.
What your rules do to the player who sets them off, such as what they are given, is up to you, so
give a role to people you trust with that.

## A worked example

This makes a room, a person, a thing and a quest with two endings, in The Long Ebb. The lines after
`>` are what you type. It takes about ten minutes. The same steps are run by the test suite, so they
work.

### 1. A place

Things belong to an area, and their ids say so: `loft.attic` is the `attic` of the `loft` area.

```session long_ebb builder
> build create area loft The Net Loft
Drafted
> goto landing.bunkhouse
Bunkhouse
> build create room loft.attic The Attic
Drafted
> build set room loft.attic description Nets hang from the beams like weather. A small round window looks at the sea wall.
Drafted
> build set room loft.attic details.window You can see right along the wall, and somebody waving.
Drafted
> build link up to loft.attic
Drafted
```

You are standing in the bunkhouse, so `build link up` joined that room to the new one, and the attic
got a way back `down`. Players cannot see any of this yet.

### 2. A thing

```session long_ebb builder
> build create item loft.whistle tin whistle
Drafted
> build set item loft.whistle description Dented at the end, as if someone had bitten it.
Drafted
> build set item loft.whistle tags [keepsake]
Drafted
> build set room loft.attic stock+ {item: loft.whistle, every: 60}
Drafted
```

A thing's name goes without "a" or "the", which the game adds. `stock` puts a thing in a room. `every` brings back another, that many minutes after the last was
taken. Use `always: true` in
place of `every` for something each new player needs, and there is another as soon as one is taken. Add `one_each: true`, and only
someone who has none with them can take it. If they lose theirs they can have another, and spares that are put down there are cleared away. The `+` adds to a list. `keepsake` is a tag that The Long Ebb understands: the tide never takes
it.

### 3. A person

```session long_ebb builder
> build create npc loft.tansy Tansy Rill
Drafted
> build set npc loft.tansy description She has a net over her knees and is losing an argument with it.
Drafted
> build set npc loft.tansy pronouns she
Drafted
> build set npc loft.tansy home landing.bunkhouse
Drafted
> build set npc loft.tansy routine [{from: "06:00", at: landing.bunkhouse, doing: mending a net}, {from: "20:00", at: loft.attic, doing: looking out of the round window}]
Drafted
> build set npc loft.tansy dialogue loft.tansy
Drafted
```

She will walk between those two places by herself. Give people `needs` too, and they go and see to
them: look at how the baker is written with `build show npc lowtown.grete`. A locked way stops them as it
stops anyone, so give someone who must pass one its key under `carries` before you first publish them.

Someone who is due elsewhere waits about a minute for a player to answer them, and three at most. Then they
say goodbye and go. Give them their own words for it with `parting`, a list of things they might say.

### 4. A conversation

A dialogue is a set of nodes. Each says something and offers replies. A reply can `go` to another
node and can `do` things. `start` picks the first node whose conditions hold.

```session long_ebb builder
> build create dialogue loft.tansy
Drafted
> build set dialogue loft.tansy start [{when: {has: loft.whistle}, go: found}, {go: hello}]
Drafted
> build set dialogue loft.tansy nodes.hello {say: "I had a whistle. I put it down in the loft and picked up forty nets.", options: [{text: "I'll look for it.", do: {begin: loft.lost_whistle}}, {text: "Bad luck."}]}
Drafted
> build set dialogue loft.tansy nodes.found {say: "Is that mine?", options: [{text: "Here you are.", do: [{begin: loft.lost_whistle}, {take: loft.whistle}, {advance: {quest: loft.lost_whistle, stage: returned}}]}, {text: "No. It's mine.", do: [{begin: loft.lost_whistle}, {advance: {quest: loft.lost_whistle, stage: kept}}]}]}
Drafted
```

Both replies in `found` say `begin` before `advance`. Someone may find the whistle before they ever
speak to Tansy, and a quest that has not begun can't be advanced. Beginning one twice does nothing.

### 5. A quest

A quest is a set of stages, starting with the first. `build create` makes that one, called `begin`. A stage moves on when something in its `advance`
list comes true, or when a dialogue advances it. A stage with an `ending` is the end.

```session long_ebb builder
> build create quest loft.lost_whistle The Lost Whistle
Drafted
> build set quest loft.lost_whistle summary Tansy put a whistle down somewhere.
Drafted
> build set quest loft.lost_whistle stages.begin {journal: "Tansy's whistle is somewhere in the net loft.", hint: "Go up from the bunkhouse.", advance: [{when: {has: loft.whistle}, to: found}]}
Drafted
> build set quest loft.lost_whistle stages.found {journal: "You have a tin whistle. It might be hers."}
Drafted
> build set quest loft.lost_whistle stages.returned {journal: "She played one note, badly, and looked delighted.", ending: returned, do: [{pay: 3}, {warm: {by: 15, npc: loft.tansy}}]}
Drafted
> build set quest loft.lost_whistle stages.kept {journal: "You have a whistle. She has forty nets.", ending: kept, do: {warm: {by: -15, npc: loft.tansy}}}
Drafted
```

### 6. Look before you publish

`build check` finds mistakes, `build diff` shows exactly what will change in which file, and `build
preview` shows a thing as a player would see it. `build playtest` puts you in a private copy of the
world with your drafts in it, where nothing you do counts.

```session long_ebb builder
> build check
problem
> build diff
Nets hang from the beams
> build preview room loft.attic
Nets hang from the beams
> build playtest
private copy
> up
The Attic
> take whistle
You take
> down
Tansy Rill
> build clock 21:00
21:00
> build leave
shared world
```

### 7. Publish

```session long_ebb builder
> build publish a loft, and somebody who lost something in it
Published
> build history
a loft, and somebody who lost something in it
> look
Tansy Rill
> talk to tansy
I had a whistle
> 1
The Lost Whistle
> journal
somewhere in the net loft
> up
The Attic
> take whistle
You take the tin whistle
> journal
It might be hers
> down
Bunkhouse
> talk to tansy
Is that mine?
> 1
returned
```

Changed your mind? `build undo` takes back your last publication, and `build undo 3` a numbered one.
Undo refuses if somebody has since built on it,
and says who. `build history 3` shows what revision 3 changed.

### Several rooms at once

`goto` can't take you to a room that is only a draft. For an area with several new rooms, draft them
all with `build create`, then `build playtest`, where drafts are real: `goto` one, `build link` it to
the next, and walk it. What you draft inside a playtest is kept when you leave. The copy itself
doesn't change until you start another.

### Three small things that help

- A reply that is done and not said takes `acts`, which finishes "Ada …": `{text: Hand it over., acts: hands over
  the box}`. Then nobody says it aloud.
- A stage's `journal` and `hint` can have passages with `when`, like a description. Someone who already has
  the whistle needs a different hint from someone who doesn't.
- A quest's `lead` is where to look for it. It is what `hint` says to a player with nothing left to do.

## Forms instead of typing

`build edit npc loft.tansy` opens a form. In a browser it sits beside the world and has a *Text* view
where you can write the definition as YAML. In a terminal it asks you for each field in turn. Forms are made from the
same schemas as everything else, so every kind of content has one.

## Writing in files

Content lives in `content/<area>/` in the world's folder, one file for each kind of thing. You can edit it with
any editor. The running game notices within a second or so and applies it. A mistake in one file is reported to
whoever builds in that area, and the last good version of that file stays in use, even over a restart. `inkwold check long_ebb`
checks the files without running anything.

```yaml room
name: The Attic
description:
  - Nets hang from the beams like weather.
  - when: {time: {after: "20:00", before: "06:00"}}
    text: The round window has a star in it.
exits:
  down: landing.bunkhouse
details:
  star: It isn't a star. It's Edda's lamp.
```

Your comments and layout survive when someone publishes from inside the game.

## Conditions and effects

Behaviour is written by putting conditions and effects together, never as code. Conditions go under
`when`. Effects go under `do`. Several conditions must all hold. Use `any` for alternatives and `not` for
the opposite:

```yaml item
name: harbour bell
description: Green, and heavier than it looks.
fixed: true
actions:
  ring:
    label: Ring the bell
    when:
      - not: {flag: rang_bell}
      - any: [{time: {after: "08:00", before: "20:00"}}, {has: common.rope}]
    do:
      - {set: rang_bell}
      - {announce: "{name} rings the harbour bell."}
      - {after: {minutes: 10, do: [{set: {name: rang_bell, to: false}}]}}
    otherwise: [{tell: Not again. Not yet.}]
```

Things and rooms can also have `triggers`, which run by themselves when an event happens: `{on: moved, do:
{tell: The door swings shut.}}`. `build rules` lists every condition, effect and event, and `build rules after` explains one. They are all in
the [reference](reference/rules.md). In text, `{name}` is the player, `{here}` the place and `{this}` the
thing itself.

## Working with others

If someone publishes a change to something you have a draft of, or edits its file, your publication is refused and
nothing is lost. Look at `build diff`, then either `build discard` your draft or `build keep` it.

## What happens to things that already exist

Definitions are what you write. The world is full of things made from them.

| You change | Then |
| --- | --- |
| A name, description, dialogue, rule or exit | Everyone sees it at once |
| An NPC's routine or needs | They set off at their next thought, within a few seconds |
| Room `stock` | New stock appears. Things already lying about stay, except spares of what is `one_each` |
| Room `residents` | More creatures come if there are too few. Those already there stay |
| A quest's stages | Players in a stage that still exists stay in it. If it is gone, the journal says they have lost the thread |
| You delete an item | Copies of it vanish from the world and from pockets |
| You delete a room | Refused while an exit leads to it. Then anyone inside is moved to the start |
| You delete an NPC | They leave, and are forgotten |

## Writing well for it

- Two or three sentences for a room. People walk through it many times.
- Name something in the description and write a `details` entry for it. It becomes clickable.
- Give a second passage a condition: an hour, a flag, a sense. Then a second visit is worth it.
- When somebody says something, let it be because they want something.
- A choice should cost something either way. If one ending is obviously right it isn't a choice.
