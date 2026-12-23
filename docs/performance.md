# Performance

<!-- Written by `uv run python -m tools.load --record`. -->

The budget is 200 players and 500 NPCs in one world. This run was on
2026-12-22, for 30 minutes.
It stayed inside the budget.

| Measured | Result | Budget |
| --- | --- | --- |
| Time to answer, middle | 4.5 ms |  |
| Time to answer, 95th percentile | 23.5 ms | under 50 ms |
| Time to answer, 99th percentile | 38.0 ms | under 100 ms |
| Slowest single answer | 140 ms |  |
| Errors | 0 | 0 |
| Lines without an answer | 0 | 0 |
| Dropped connections | 0 | 0 |
| Server memory, after settling and at the end | 221 MB, 223 MB | no more than 10% growth |
| Processor, of one core | 31% |  |

**Hardware.** 13th Gen Intel(R) Core(TM) i7-13620H (10 cores, 16 threads), 16 GB, Windows 11, Python 3.15.3. The players ran on the same machine.

**What they did.** Each player sent a line about every 4 seconds, 93349 in all:
walking, talking, looking and asking for help. Times are from sending a line to receiving its
own answer over a WebSocket. The world was The Long Ebb with a long street added, full of people
with routines and needs who are always walking somewhere.

**What it doesn't show.** Real networks, thousands of players, or everyone standing in one room.
When a hundred people share a room every sentence is sent a hundred times, and that is what
will run out first.

Run it again with `uv run python -m tools.load --minutes 30 --record`.
