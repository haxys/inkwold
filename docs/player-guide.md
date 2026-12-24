# Player guide

This is about playing The Long Ebb. Most of it is true of any game on this engine, and typing
`help` in the game tells you the rest.

## Your first ten minutes

You arrive on a cart with a crate. Your journal says what to do with it, and following it teaches
you everything you need. Type what you want to do in plain words, or click anything underlined.

```session long_ebb player
> look at tam
Tam
> take the crate
You take
> down
Roadhead
> south
Weighhouse
> talk to oda
crate
```

People offer you things to say. Pick one by number, by clicking, or by typing something like it.
Ask about anything else with `ask Oda about the tide`.

If you are stuck, `hint` or "what now" gives you a nudge and `journal` reminds you what you were doing. `help`
suggests what is useful where you are, and `help` with any word searches everything.

## Reading the screen

The story runs down the middle. Dotted words are worth looking at. Beside it are the map, who and
what is here, your journal, and a panel for each thing the game keeps track of. The strip down the
middle of The Long Ebb is the tide.

Everything works from the keyboard:

| Key | Does |
| --- | --- |
| `/` | Go to the command line |
| `Tab` | Complete what you are typing |
| `↑` `↓` | Earlier lines |
| `Alt`+`M`, `Alt`+`H`, `Alt`+`L` | Map, what is here, the story |

New text is announced to screen readers as it arrives. In Settings you can turn off announcements of
people coming and going, make the text larger, and choose light or dark.

## Getting about

Use directions, or their first letters. Once you have been somewhere, `travel to the market` walks
you back, and so does clicking it on the map. `go back` undoes your last step, `where is Oda` says where you
last saw somebody, and `follow Bo` keeps you with a friend. A walk stops before a step you might regret, such as
onto the flats with the tide coming in. You can still take that step yourself.

You can do several things in a line: `take lamp, then go north and look`. A number does it to that many: `drop 4 pebbles`.

## The things that make Sill itself

**The tide.** The flats beyond the Low Gate are dry for part of each tide. Watch the Tide panel. If
the sea catches you it puts you ashore, minus something you were carrying.

**The salt.** Walls keep what happened near them. `recall` lists what a place holds and `recall 1`
shows you one. A glass blank from the glasshouse lets you `cast` a moment and take it away as proof.

**Rumors.** People repeat what they saw, and get it wrong. `ask Hob about rumors`, then `rumors` to
see what you have been told and by whom. `any news` asks whoever is here. `show` someone a cast and they will believe it instead.

**Trade.** `wares`, `buy bread`, `sell rope`. Somebody made everything on the shelf. If the baker runs
out of flour there is no bread. `work` earns a wage, and `gather` picks up what grows on the flats.

**The compact.** `compact` shows the town's laws. In the Moot Hall you can `propose` one, and if
someone seconds it the town votes. You can change prices, rules, and in the end the sea.

**Your sense.** You are asked early on whether your ears, eyes or hands are the sharp ones. It
changes what you are told about places. Someone with a different answer knows things you don't.

## Other people

`say` speaks to the room, `whisper` to one person, `message` to someone anywhere. `who` lists who is
awake. `emote grins` shows you grinning.

## Leaving

You can have several characters on one password. `new character Nell` begins again as someone new, `characters` lists
them, and `play as Ada` changes back. `delete character Nell` takes one away for good, with everything they have, once you
have confirmed it. You can't delete whoever you are playing.

Close the window when you like. You come back to the same spot in the same conversation. Type
`password` to set one, if you want to come back from another device. In a plain terminal you need one to come back at all.

## Dead Air

Sign the log in the lobby, fetch records from the library, and keep the studio on the air.

```session dead_air player
> in
Lobby
> sign in
23:50
> north
The Hall
> east
Record Library
> take blue hour
You take
> west
> west
The Studio
> air blue hour
On the air
> board
Blue Hour
```

## Cairnhold

Take what you need from the rack, and hold it or wear it. When something shows you what it is about to
do, answer it: block, dodge or shove. You have about six seconds, so type the first letter and press Tab, and then you go back to attacking.

```session cairnhold player
> take sword
You take
> hold sword
in hand
> take coat
You take
> wear coat
You put on
> inventory
You are holding a plain sword
> talk to ide
a sword off my rack
> north
The North Road
```

You get better at whatever you do. “Skills” shows how you are doing, and what a new level lets you choose. “Spells”
shows what your Ember can do, and “sneak” may get you the first blow.

Practice alone takes any skill to 40. To get past that, “devote arms”, or whichever it is. You can be devoted to three, so choose what you
like doing. At 60 each skill offers two more perks, and you can have one of the two.

“Past” lets you say who you were before you came up the road: a soldier, a lamp-keeper, a poacher, a forge hand, a hedge healer or a peddler. You start a little
ahead in two skills, and later something from that life catches up with you.

Some people always have work. Say “work” to them, or read the notices on the square to find them. Bera wants things that you made, and
pays better than the shops.

You can live without fighting. Dig, pick and cut what you find with “gather”, turn it into something with “make”, “brew” or
“bind”, and sell it where “wares” works. “Leave knife for 20” puts your work on a shelf at your own price.

With other people, “party invite” someone and you share what you bring down, and some steps of a quest. A guild lasts longer than an
evening. “Deal with” someone to swap things safely, “write to” anyone who is away, and send parcels from the square. “Home”
shows the rooms, lockers and stalls that can be yours. A stall sells what you leave on it while you sleep. A guild has a
bank on the square: “guild deposit 20 silver”, or “guild deposit knife”. “Guild bank” shows what is in it, and who moved what.
“Guild projects” shows what you could all work towards. It takes silver, goods and deeds from any of you, and everyone in the guild has something from it afterwards.

Four creatures are too much for one person. “Look” at something before you attack it, and it says so if it is one. They start nothing. Some of their blows land on all of
you, and some take hold of one of you until a friend types “free”. The heaviest take two or three of you, all typing “shove” before it lands.

Four factions want different things for the valley: the Watch, the Lamplighters, the Owls and the Delvers. “Factions” says where to find
them. Do something for one and it thinks better of you, and its rival a little worse. You can belong to one at a time. As you
rise, you are lent more, and a room with a shop in it opens to you.

What everyone does for them also decides who has the road at night, and who keeps the way across the hills. Whoever is ahead opens a road that anybody can use, until the
other side catches up. “Factions” shows how it stands.

When the valley has nothing left to show you, there is more. A path goes east from the still pool in the fen, to a village that has come up out
of a lake. Steps go down from the flooded level of the mine. On the far side of the Cold House is a moor, and somebody lives on
it. Each is harder than the one before.

If you fall, you wake by the Long Hearth with everything you had. People can fight each other only in the
ring, below the drill yard. There, both of you see each swing coming: “block” a quick cut, and “shove” somebody who is going for a “heavy” one. A “feint” looks
heavy until it lands.

The [command reference](reference/commands.md) lists every command in every game.
