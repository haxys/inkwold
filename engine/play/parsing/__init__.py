"""Reading what players type.

Each module builds on those before it: ``words`` splits a line, ``reader`` knows what a player can
see and reach, ``nouns`` finds what words name, ``slots`` and ``commands`` say what can be asked
for, ``fitting`` tries a line against a command, and ``parser`` puts them all together.
"""
