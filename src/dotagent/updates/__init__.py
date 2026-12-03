"""The programs Dot keeps up to date itself (item 2488): Claude Code, OpenCode and Firecrawl Local.

:mod:`dotagent.updates.plan` says, with no I/O, how a program was installed, which version it should go to and the
commands that put it there; :mod:`dotagent.updates.registries` reads the newest versions from npm, crates.io and PyPI;
:mod:`dotagent.updates.service` checks, installs, checks again and goes back; :mod:`dotagent.updates.state` keeps
what the last check found, which ``dotx doctor`` reads."""
