# 7. A name is enough to start

**Why it came up.** Making someone register before they have seen anything loses them. An account with no password can't be used elsewhere.

**Decision.** Joining takes a name. The browser is given a token, of which the server keeps only a hash. A password can be set later, and is hashed with Argon2id.

**What follows.** Someone who clears their browser without having set a password loses that character. The game suggests setting one.
