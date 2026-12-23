# 6. The browser client has no build step

**Why it came up.** The client must be polished, but it is mostly text, and every tool added is one more thing a newcomer has to install.

**Decision.** It is plain JavaScript modules, one style sheet and two bundled fonts, served as they are. Games add a style sheet of their own.

**What follows.** A checkout runs with uv alone. There is no type checking of the client. Browser tests cover it.
