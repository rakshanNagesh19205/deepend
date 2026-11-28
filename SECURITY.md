# Security policy

## Report a security problem

Do not open a public issue for a security problem. A public issue shows the problem to everyone before a fix is ready.

1. Go to the [Security tab](https://github.com/rakshanNagesh19205/deepend/security) of this repository.
2. Click **Report a vulnerability**.
3. Fill in the form. Only the maintainer can see your report.

I try to reply within 7 days. I tell you when a fix is ready, and I credit you in the advisory if you want.

## What to include

- What the problem is, and what an attacker can do with it.
- The steps to make the problem happen.
- The deepend version (see [CHANGELOG.md](CHANGELOG.md)) and your operating system.

## Supported versions

Only the latest version gets security fixes. deepend is in beta, so update to the latest version before you report.

## What counts as a security problem

deepend runs on the learner's computer inside Claude Code. These problems are in scope:

- A hook, a monitor, the `bin/deepend` command, or the MCP server runs a command that the learner did not expect.
- deepend reads, changes, or sends files outside the course folders, `~/deepend`, or `~/.deepend`.
- An API key (for example the Firecrawl key) leaks into a log, a page, a chat, or a network request to the wrong server.
- Text in a source page, a video caption, or a learner file makes the tutor follow hidden instructions (prompt injection).
- Text in `SKILL.md`, the command files, the prompts, or `INSTALL.md` tells Claude to do something unsafe.

These problems are out of scope:

- Problems in Claude Code itself. Report them to [Anthropic](https://www.anthropic.com/responsible-disclosure-policy).
- Problems in a website or a service that deepend reads. Report them to the owner of that site.
