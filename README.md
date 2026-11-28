# deepend

**Learn anything new by building. deepend takes free resources and teaches them in order, the way a paid course does.**

Free sources, free tools, and a tutor at your side in Claude Code.

> **Status: beta.** The version is in [CHANGELOG.md](CHANGELOG.md). It works end to end on a Mac. It is not tested on Windows or Linux yet, and no real learner has finished a whole course with it yet. See [Known limits](#known-limits-beta).

Free docs, tutorials, and videos are everywhere. But they come in no order, and most people watch and read for hours before they build anything. deepend turns that around. Say what you want to learn, or give it a link. deepend finds free sources, reads them for you, and plans short modules in a teaching order. Then you start building on day one.

A companion in Claude Code stays with you the whole time. It gives a hint when you are stuck, checks your work, quizzes you, and remembers what you learned. You read or watch only the small part you need, at the moment you need it. The goal: when something breaks, you know how to fix it yourself.

## What it does for you

- **Finds free sources for you.** Say what you want to learn, for example "langchain". deepend looks for the official docs, free tutorials, and free video series. It removes paid courses, and you pick the sources.
- **Reads the sources for you.** deepend reads web pages, video captions, and your own files (PDFs, slides, ebooks). It downloads no video. Reading costs no Claude tokens.
- **Plans the course as short modules, in a teaching order.** Each module is one short reading page and one small build. The small builds add up to the course projects. The plan aims at about half of the time that the course page lists.
- **Gives you a reading page in place of the video.** A short, plain page for each module, with links to the exact source page or video moment. Select any text on the page to ask your tutor about it.
- **Builds with you, one step at a time.** You read, you build, the tutor checks. You write the key part yourself. Help fades as you get stronger, and comes back when you struggle.
- **Breaks things on purpose.** At the end of each milestone, the tutor breaks your build with the ideas you learned, and you find the fault. Then 3 quiz questions, and one question that makes you curious about the next part.
- **Uses free tools only.** If a course uses a paid service, deepend finds a free path: a self-hosted version, a local model, or sample data. You pay nothing beyond your Claude plan.
- **Remembers what you learned.** Notes on what you know well and what you missed, with short reviews after 1, 3, 7, and 21 days. With Notion, each finished lesson goes to Notion by itself.
- **Ends with a portfolio.** The course capstone, plus one capstone of your own design without hints, pushed to a private GitHub repository.

## What you need

- **A Claude plan (Pro or higher) and Claude Code.** deepend runs inside Claude Code and uses your plan.
- **Windows only:** Git for Windows.

You do not need to know Python. deepend sets up what it needs by itself.

## Install

1. Open Claude Code.
2. Paste this message and press Enter:

```
Install deepend from https://github.com/rakshanNagesh19205/deepend. Follow its INSTALL.md.
```

3. Answer Claude's questions. Claude asks before it changes anything on your computer.

This takes about 5 minutes.

Another way, if you know Claude Code plugins. In Claude Code, type these 2 commands one at a time, and wait for each to finish:

1. `/plugin marketplace add rakshanNagesh19205/deepend`
2. `/plugin install deepend@deepend`

Then type `/exit` and start Claude Code again, so the plugin loads.

## Start a course

1. Open Claude Code in any folder.
2. Type `/deepend:add` and say what you want to learn, for example "langchain". Or paste a link: a YouTube playlist, free docs, or a tutorial.
3. Answer a few short questions. deepend shows how much of your Claude plan the course needs and lets you pick a pace.

deepend makes a folder for the course in `~/deepend`. Everything for that course stays in its folder. You never make or move into folders yourself.

```
~/deepend/
  how-i-use-llms/        one folder for each course
    projects/            what you build, one folder for each project
    kb/                  your notes
    progress.md          your progress
  ai-prompting-for-everyone/
    ...
```

deepend then reads the course. You always see what it is doing:

- A progress page opens in your browser, with a progress bar, the time left, and a "last sign of life" light.
- Claude tells you each step in the chat, and warns you at once if something is slow or stops.
- A bar at the bottom of Claude Code shows the progress too.

When the course is ready, deepend shows a short course overview: the modules, the milestones, the capstones, the free tools, and the time. You start the first module in the same window.

## How a module works

1. **Try first (the first module only).** One small task of 3 minutes from your own work, before you read.
2. **Read.** A reading page opens in your browser: the idea in 3 lines, 2 to 5 short parts, and 2 questions to check yourself. Select text and choose "Ask about this" to ask your tutor. Say "ready" when you finish.
3. **Build.** The tutor gives one step at a time. You do it, and the tutor checks.
4. **Check.** The tutor reads your work and asks one "why" question. The module then gets its check mark.

## Come back to a course

Open Claude Code in any folder and type `/deepend:learn`. You see your courses, newest first:

```
 1. How I use LLMs                  2/8 projects    1 h ago
 2. AI Prompting for Everyone       0/6 projects    3 days ago
```

Pick one, and you continue right there, in the same window, where you stopped: the same module, at the same stage (read, build, or check). After a pause of a few days, the tutor starts with one short question about the last module.

## While you learn

You can talk to the tutor in plain words. You do not need to remember commands.

| Say this | What happens |
|---|---|
| "What's next?" | You get the next module and its first step. |
| "ready" | You finished the reading page. The build starts. |
| "I'm stuck on ..." | You get a hint. Ask again for a bigger hint. |
| "Check my work" | The tutor runs the checks and tells you what passes. |
| "Quiz me" | 5 short questions about your own project. |
| "Break it" | The tutor breaks your working project. You find and fix the problem. |
| "I'm done" | You explain your project in a few sentences. The tutor saves what you learned. |
| "Review" | A few questions on ideas from earlier days. Ideas come back after 1, 3, 7, and 21 days, so you keep them. |

Each phrase also has a command, such as `/deepend:stuck` or `/deepend:quiz`. Type `/deepend:help` to see them all.

## What deepend can learn from

| Source | What deepend reads |
|---|---|
| A topic, for example "langchain" | deepend finds free sources (docs, tutorials, video series), and you pick. |
| Free web pages | A docs section or a tutorial, and the lesson pages that it links to, up to 60 pages. |
| YouTube | One video or a playlist, from its captions. A long video with chapters becomes one lesson for each chapter. |
| Your own files | A folder or a ZIP: captions, transcripts, Markdown, PDFs, slides (`.pptx`), Word files, or ebooks (`.epub`). |

deepend never gets around a paywall or a sign-in. It reads only what you can open yourself.

## How much of your Claude plan it uses

Reading a course uses part of your Claude plan. Before it starts, deepend shows the cost and asks you to pick a pace:

- **Miserly (the default):** uses only a small part of what is left in your plan, and continues later.
- **Balanced:** uses about half of what is left.
- **Fast:** finishes in as few runs as possible.

If your plan reaches its limit, deepend stops, keeps its work, and tells you when it can continue.

## Recommended (free)

Claude offers these during the install, and again after your first finished module. Each one is free, and deepend works without them.

| Add-on | What it gives you | Cost |
|---|---|---|
| Notion | Your lessons, notes, projects, and progress on your phone, your laptop, and the web | Free when you use it on your own |
| Firecrawl account | More of the good pages from big docs sites, and your own limit of 1,000 pages each month | Free, no credit card |
| GitHub | Each finished project in its own private repository, as a portfolio | Free |

You never paste a key into the chat. For Firecrawl, a small page opens on your computer, and the key stays there.

## Known limits (beta)

- **Tested on a Mac only.** Windows and Linux are not tested yet.
- **Tested with simulated learners, not real ones yet.** In the last full test, 80% of the tutor checks passed, but only 1 of 10 simulated learners did a new task alone at the end. The fixes since then are not measured yet.
- **The plan and the reading pages come from a model.** Check commands and numbers against the official docs. The tutor does this too.
- **Questions from a reading page go through copy and paste.** The page copies a ready message; you paste it in Claude Code.
- **Topic mode and web pages are new.** deepend reads pages with the free Firecrawl service. When its free limit is used up, deepend reads the rest with MarkItDown, and a few pages that build their text with JavaScript can come back empty.
- **The time estimates are first guesses.** Tell the tutor when a module takes much more or much less time.

Tell us what breaks: type `/deepend:feedback` in Claude Code. It shows you a short report first (no course text), and sends it as a GitHub issue only after you say yes.

## Your course content stays private

deepend is a study tool for content that you can already open. The text that it reads stays on your computer. deepend never uploads it or puts it in a git repository. Follow the terms of each site, and do not share the content.

## Help

- Something does not work? Tell Claude Code in your own words, for example: "deepend cannot read my course." Claude can run `deepend doctor`, which finds most problems and says how to fix them.
- Common problems and fixes: see the troubleshooting table at the end of [INSTALL.md](INSTALL.md).
- All commands, settings, and technical details: see the [deepend guide](docs/GUIDE.md).
- What changed in each version: see [CHANGELOG.md](CHANGELOG.md).

## License

MIT. The license covers the deepend code only. It gives no rights to any course content.
