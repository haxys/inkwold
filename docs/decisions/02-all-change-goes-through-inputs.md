# 2. All change goes through inputs

**Why it came up.** Recovery after a crash, replay, private playtests and debugging all need to know exactly how a world came to be as it is.

**Decision.** The world changes only in `Simulation.apply(input)`. Ticks, commands, arrivals and publications are all inputs. Randomness comes from one seeded generator inside the snapshot.

**What follows.** A checkpoint and a journal are the whole persistence story. Game code must never read the clock or use `random`. Tests replay random sessions to catch it when it does.
