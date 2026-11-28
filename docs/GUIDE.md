# deepend guide

The details behind the [README](../README.md): every command, setting, site, and file.

## How it works

1. **Ingest:** deepend gets the captions (no video download) and stores one normalized course file.
2. **Prepare:** Claude corrects the transcript, plans projects, and writes each project spec, reading chapter, tutor notes, and checks.
3. **Index:** deepend builds a local search index. An MCP server gives Claude Code access to every course.
4. **Learn:** you run the loop in Claude Code: `/deepend:review` (when ideas are due) → `/deepend:learn` → `/deepend:stuck` → `/deepend:check` → `/deepend:quiz` → `/deepend:gap` → `/deepend:chaos` → `/deepend:done`.

## Install

See [Install](../README.md#install) in the README and [INSTALL.md](../INSTALL.md).

## Add a course

**Easiest:** in Claude Code, type `/deepend:add` and paste the course URL. Claude imports the course, shows your current Claude usage and what the course costs, asks you to choose a pace (Miserly is the default), and then prepares it. You do not need any other command. The sections below are for the terminal.

`deepend add` runs ingest and prepare in one command. Before it prepares, it shows the cost and asks you to pick a pace (miserly, balanced, or fast). It uses only that share of your Claude limit in each run, then stops and saves its place, so the rest stays free for your own work. Run the same command again later to continue. See "Usage and profiles".

### A topic (about 5 minutes)

1. Run `deepend topic "langchain"` (or type `/deepend:add langchain` in Claude Code).
2. deepend searches for free sources: the official docs, free tutorials, and free video series. It follows up to 3 "best free resources" pages one level deep. It removes paid courses and sites that need a sign-in.
3. It prints a numbered list. Each line says the kind of source and about how many pages it has.
4. Run `deepend topic "langchain" --pick 1,3` with the numbers that you want.

The search and the checks cost about 15 to 25 Firecrawl credits and no Claude tokens. The pages that deepend checked are saved, so the build reads them again for 0 credits. When the lessons come from more than one source, the plan orders the modules by what you build, not by source.

### Free web pages (about 5 minutes)

1. Run `deepend add "<link>"`, for example the first page of a docs section or a tutorial.
2. deepend reads the page and the lesson pages that it links to under the same path, in the order of the page, up to 60 pages. If the page has few links, deepend looks in the site's `sitemap.xml` (0 credits).
3. It leaves out pages such as API reference, changelogs, blog posts, and sign-in pages, and text that repeats on most pages (menus, "Edit this page").

| Option | What it does |
|---|---|
| `--also "<link>"` | Adds one more source. Repeat it for more. |
| `--max-pages 30` | Reads at most 30 pages (default 60). The first source gets half, the others share the rest. |
| `--link-prefix /docs/tutorials/` | Follows only lesson links under this path. |

A page that mostly links to other sites (for example "the 10 best free resources for X") is a **list page**. deepend does not read it as a lesson. Use topic mode to read the sources that it names.

**How deepend reads pages.** All reading happens in deepend's own code, so it uses no Claude tokens.

1. **Firecrawl**, first. With no account, deepend uses Firecrawl's free service. It has about 1,000 credits each month for each network: 1 credit for each page, and 2 credits for each 10 search results.
2. **MarkItDown** (Microsoft, MIT), when Firecrawl stops: the free credits are used up, there are too many requests, or the service does not answer. MarkItDown reads plain web pages. A page that builds its text with JavaScript can come back empty.
3. **Saved pages.** Each page is saved in `~/.deepend/pages/`. A second run reads it for 0 credits.

**Free Firecrawl account (recommended, free, no credit card).** It helps deepend find more of the good pages on big docs sites, and it gives you your own limit of 1,000 pages each month. On the free service with no key, other people on your network can share the limit.

1. Sign up at https://www.firecrawl.dev/app/api-keys (free, no credit card).
2. Run `deepend key firecrawl`. A page opens on your computer.
3. Paste your key in the page and click Save.

The key stays in `~/.deepend/keys.json`, which only you can read. It never goes into the chat or into a course folder. `deepend key firecrawl --status` says if a key is set, and `--remove` deletes it. The environment variable `FIRECRAWL_API_KEY` also works.

**Your own Firecrawl server (optional).** Firecrawl is open source (AGPL-3.0). If you run your own server, set `FIRECRAWL_API_URL` to its address, for example `http://localhost:3002`. deepend then uses it, with no credit limit.

### YouTube (2 minutes)

1. Copy the video or playlist URL.
2. Run `deepend add "<url>"`.

A long single video with chapters becomes one lecture for each chapter. Use `--split-chapters no` to keep it as one lecture. Use `--lang es` for another caption language.

### Your own files (any platform)

1. Put the files in one folder. Each subfolder becomes a chapter. Leading numbers set the order.
2. Run `deepend add <folder>`. A `.zip` file also works.

| File type | How deepend reads it |
|---|---|
| `.vtt`, `.srt` | Captions, with their times |
| `.txt` | Transcripts, with `[mm:ss]` times if the file has them |
| `.md` | Text, with code blocks kept exactly |
| `.pdf`, `.pptx`, `.docx`, `.epub`, `.html` | Handouts, slides, Word files, ebooks, and saved web pages, with MarkItDown |

### Better transcript correction (optional)

1. Add `--repo <folder>` with the course code repository. deepend adds its names to the glossary.
2. Add your own terms, one for each line, to `.deepend/glossary.txt` in the course folder (`deepend where <course>` prints it).
3. Run `deepend prepare <course> --force --steps digest,plan,specs,index`.

Each fix that Claude is not sure of is marked `[?]`. All fixes are listed in `.deepend/corrections.md` in the course folder.

## Learn (in Claude Code)

1. Open Claude Code in any folder.
2. Type `/deepend:learn`. With more than one course, add its name, for example `/deepend:learn langchain`.

| Command | What it does |
|---|---|
| `/deepend:add [source]` | Guided setup for a new course: import, usage and pace, preparation. |
| `/deepend:help` | Lists every command and your best next step. |
| `/deepend:learn [course]` | Starts or continues the course, one module at a time: read the page, build, check. At the start of a course, it shows the course overview. |
| `/deepend:ask <message>` | A question from a reading page. The page writes this message for you: select text, then "Ask about this". |
| `/deepend:project [course] [project]` | Works on one whole project without the module plan (the older way). |
| `/deepend:review` | Spaced review: 3 to 5 questions on ideas from your notes that are due today. Ideas come back after 1, 3, 7, and 21 days. A correct answer on a later day makes an idea "mastered". |
| `/deepend:stuck <question>` | Tool and file questions get a direct answer. Course ideas get a hint ladder: H1 points to the idea, H2 to the lesson and time, H3 gives the answer after one attempt. `/deepend:stuck skip` gives the answer at once, then one small step without help. |
| `/deepend:check` | Grades your build against the "Done when" list. |
| `/deepend:quiz` | Five questions about your own build, one at a time. Misses become gaps. |
| `/deepend:gap` | Makes up to three small projects (about 30 minutes each) for your gaps. |
| `/deepend:chaos [easy\|medium\|hard]` | Copies your working build, breaks it in a hidden way, and gives you only the symptom. |
| `/deepend:done` | Explain-back, then updates `kb/`, offers to push the project to GitHub, and runs `/deepend:sync`. |
| `/deepend:sync` | Updates `progress.md`, `review.md`, and Notion. Pushes only pages that changed. |
| `/deepend:progress` | Projects, hints used, quiz scores, gaps, and mastered concepts. |

A project is done only after the checks pass, the quiz is complete, and the explain-back is accepted. In the module flow, the projects of a milestone become done after its "break it" round and its quiz.

### Modules, milestones, and reading pages

`deepend modules <course>` makes the module plan with one model call (`/deepend:learn` runs it when it is missing). The plan follows the course order. Each module has one short reading page and one mini build, and the mini builds add up to the course projects.

1. **Time.** The plan aims at about half of the time that the course page lists (`--listed-hours`), and never more than 75% of the video time. A large build or a first sign-in gets more minutes.
2. **Setup first.** When a build needs a free tool to install (for example self-hosted n8n or Ollama), module 0 sets it up. The tutor tests a tool that is already installed and does not install it again.
3. **Free only.** Each paid tool gets a free path. A trial is not a free path.
4. **Milestones.** Small projects in a row join into milestones of about 2 hours of video. Each milestone ends with a "break it" round, 3 quiz questions, and one curiosity question.
5. **Reading pages.** `deepend lesson <course> [module]` writes the page with one model call the first time and opens it. The same Markdown is the HTML page, the Notion page, and the tutor's view (`get_lesson`). Beginner and second-language learners get pages of about 320 words.
6. **Help that fades.** The learner model (`deepend learner <course>`) uses the last 3 modules: the check result, the "why" answer, the hints, and the real minutes. It sets the help level: show, guide, fade, or solo. It does not use "learning styles".

`deepend overview <course>` prints the overview again.

### Project types

Each project has an origin and a type.

| Field | Values | Meaning |
|---|---|---|
| origin | `course` | The instructor builds it in the lectures. |
| origin | `invented` | The course has no build here, so deepend designs a task. The tutor marks these answers "not from the course" and checks them against official docs. |
| type | `build` | Working code, a workflow, or a config. |
| type | `analysis` | Findings from data: a notebook, a query, a chart, or a short report. |
| type | `scenario` | A written plan, a decision memo, a design document, or a role-play with the tutor. For soft-skill and strategy courses. |
| type | `capstone` | One final invented project that uses most course concepts together. It has a "deep end" check with no hints. |

A course with no projects at all still gets a full path: invented projects of the type that fits the subject, then the capstone.

### Your context (learner.md, 2 minutes)

1. Open `learner.md` in your deepend folder.
2. Fill in your role, tools, goals, and the data or systems you can practice on.
3. Run `deepend prepare <course> --force --steps plan,specs` for courses that you already added.

Invented projects and the capstone then use your own work. Each course project also gets a "Stretch" task for your context.

### Knowledge base and diff mode

`/deepend:done` writes one file for each concept to `kb/`. A new concept starts as `learning`. It becomes `mastered` only after a correct answer in a review on a later day (`/deepend:review`). A later project that uses the concept again does not take the mastery away.
When you add a new course, the plan skips mastered concepts. `/deepend:learn` offers a 3-question test-out for those projects.

### Firecrawl in the tutor (optional, 1 minute)

This is separate from the page reader. With this connection, the tutor can check one official docs page during a lesson, for example to check a command from a transcript. Each page that the tutor reads this way uses Claude tokens, so the tutor says so first.

1. Run `claude mcp add --scope user --transport http firecrawl https://mcp.firecrawl.dev/v2/mcp`.

The tutor never uses this connection to read a whole course. deepend's own code does that, with zero tokens.

### Portfolio in Notion (optional, 2 minutes)

Your notes, projects, and progress then open everywhere: phone, laptop, and the web. Notion is free forever when you use it on your own.


1. Run `claude mcp add --scope user --transport http notion https://mcp.notion.com/mcp`.
2. In Claude Code, run `/mcp` and sign in to Notion.

`/deepend:sync` builds this structure. It uses a "Deepend Learning" page if one exists, and makes one if not:

```
Deepend Learning                 one line per course, with a progress bar
└── <Course> — Dashboard         next action, progress bar, current project
    ├── Projects   (database)    one row per project: status, type, quiz, hints, GitHub link
    ├── Notes      (database)    one page per concept, mastered or learning
    └── Review                   checklist of concepts to review
```

`deepend notion render` writes every page locally first. The tutor pushes only the pages that changed, so a sync costs few tokens. Without Notion, you still get `progress.md` and `review.md` in the same layout.

Each lesson goes to Notion by itself when its module gets its check mark: the tutor runs the sync in the same reply. A lesson that is not done stays local, unless you select "Save to Notion now" on its page. After the first sync, the page shows "Open in Notion".

### One GitHub repository per project (optional)

`deepend publish <course> <project>` makes a **private** repository for the project, adds a portfolio README, and pushes your code. It stops if it finds a possible secret (an API key or a `.env` file). Gap projects go into a `gaps/` folder of their parent project. You need the GitHub CLI: `gh auth login`.
Add `--public` only after you check the code. Course builds can contain the instructor's code.

## Usage and profiles

deepend needs Claude Code, which comes with every paid Claude plan. Claude Pro is enough. Your Claude limit is shared with your other Claude work, so deepend takes only a small part of it.

| Setting | `pro` (default) | `max` |
|---|---|---|
| Models | Sonnet for all steps | Sonnet, Opus for plans and specs |
| Effort | `medium` for all steps | `medium` for lectures, `high` for plans and specs |
| `max_calls_per_run` | `auto`: sized from your pace and your current usage, then a clean stop (the next run continues) | no cap |
| Specs | written one at a time, when `/deepend:learn` reaches a project | all written up front |
| Lecture pass | the model lists only fixes, 6 lectures per call; lectures under 60 words get no call | the model rewrites each transcript |

**Pace.** Each course has a pace: `miserly` (at most 20% of what is left in your 5-hour window per run, the default), `balanced` (about 45%), or `fast`. `/deepend:add` asks you. deepend reads your real 5-hour and weekly usage from the Claude Code status line, logs the tokens of every call, and learns what a call costs on your plan. Above 70% weekly usage, it keeps every run very small. `deepend estimate <course>` shows the numbers.

Every pipeline call also replaces the large default Claude Code system prompt with a short one, which saves thousands of tokens per call.

If Claude reports a usage limit, deepend stops at once, keeps everything it finished, and tells you to run again after the reset.

Edit `config.json` in your deepend folder to change the profile or any single key, for example `{"profile": "pro", "max_calls_per_run": 30}`.

| Key | Values |
|---|---|
| `backend` | `claude-cli` (your Claude plan through `claude -p`, default) or `api` (needs `ANTHROPIC_API_KEY`) |
| `profile` | `pro` or `max` |
| `models`, `effort`, `max_calls_per_run`, `jit_specs`, `digest_mode`, `lectures_per_call`, `concurrency` | override one profile value |

Edit `style.md` in your deepend folder to change how every spec, chapter, and reply is written.

## Companion

The tutor works without commands. Say "I'm stuck", "quiz me", or "I'm done", and it runs the right step. It writes notes on its own when you fix an error or miss a concept, and it tells you in one line. At the start of each session it greets you with the single best next step.


## Progress indicators

deepend is never silent while it works. While Claude answers a model call, a heartbeat refreshes the status every 5 seconds, so "no news" always means that something is wrong.

- **Progress page.** A long job (export, prepare, spec) opens a page on your computer, `http://127.0.0.1:<port>`. It shows the step, a progress bar, the time left, a "last sign of life" light, warnings with what to do, your plan usage, and a list of what happened. It stops by itself 10 minutes after the job ends. `deepend watch` opens it by hand. Set `"progress_page": false` in `config.json` to turn it off.
- **Claude tells you.** The plugin runs `deepend events --follow` as a monitor. Each job start, each 25%, each warning, and each result reaches Claude, which tells you in one line in the chat.
- **Status line.** A bar at the bottom of Claude Code, for example `deepend · prepare · reading lectures · ▓▓▓░░░░░░░ 6/22 · waiting for Claude: 1 call, longest 1m 20s · 4 min · about 9 min left`.
- **Desktop notifications.** One when a job ends, and one when Claude has not answered for 5 minutes. They make no sound. Set `"notify": false` in `config.json` to turn them off.

If a job ends without a result (for example, the computer went to sleep), every place says so, and the work that finished stays saved. A model call that takes more than 8 minutes stops the run cleanly; the next run continues.

## Scripts (zero tokens)

The tutor uses these scripts for every repeated task, so tokens go only to hints, grading, and explanations. When a script fails, the tutor fixes it, adds a test, shows you the diff, and logs it in `tools/CHANGELOG.md`. Your own scripts go in `tools/`; updates never overwrite that folder.

## Commands

```
deepend init [--force]                         make this folder a deepend workspace (--force updates the tutor files, keeps style.md and learner.md)
deepend where                                  print the deepend workspace for this folder, or none
deepend add <link | folder | zip> [--also L] [--max-pages N]   ingest + prepare (any source)
deepend topic "<topic>" [--pick 1,3]           find free sources for a topic, then build from the picks
deepend key firecrawl [--status | --remove]    save a free Firecrawl key in a local page (never in the chat)
deepend feedback [--note "..."] [--send FILE]  a short report for a GitHub issue; sent only with --send
deepend ingest <kind> <source>                 ingest only (deepend ingest --help lists the kinds)
deepend prepare [course] [--force] [--steps digest,plan,specs,index] [--repo DIR]
deepend status [course]                        progress
deepend search "<query>" [--course C]          search transcripts
deepend spec <course> <project>                write one project spec now
deepend check <course> <project>               run the "run" checks; prints failures only
deepend chaos <course> <project>               copy a working build for chaos mode
deepend kb add "<concept>" [--failure ...] [--status mastered|learning]
deepend publish <course> <project> [--public]  one GitHub repository per project
deepend notion render | set-id | mark-synced   Notion pages (used by /deepend:sync)
deepend modules <course> [--listed-hours H] [--force] [--show]   make the module plan (1 model call)
deepend overview <course>                      the course overview
deepend lesson <course> [module] [--all] [--force] [--no-open]  write and open a reading page
deepend learner <course>                       the learner model: mastery, pace, time left
deepend estimate <course> [--json]             cost, your usage now, and pace options
deepend pace <course> miserly|balanced|fast    set the pace for a course
deepend brief                                  session brief at session start: the full brief in a course folder, one line elsewhere
deepend statusline [--install]                 progress line (--install: show it in every Claude Code session)
deepend mcp                                    MCP server (Claude Code starts it)
```

Every prepare step resumes. If a step fails, run the same command again. Only the missing parts run.

## Limits

1. YouTube captions come through yt-dlp. YouTube can change its site. If an import stops working, run `deepend doctor`.
2. Captions are not the whole course. Code on screen is not in the transcript. Each spec lists "Watch only if needed" timestamps for visual-only moments.
3. If a caption skips a sentence, Claude cannot recover it.
4. Your course license covers personal study only. Keep all output private. Do not share or publish it.

### What does not work yet

| Source | Does not work | Do this instead |
|---|---|---|
| YouTube | Videos with no captions, and private videos | Use a video with captions, or give deepend a folder of transcript files. |
| Web pages | Pages behind a sign-in or a paywall | Nothing. deepend reads only free public pages. |
| Web pages | Pages that build their text with JavaScript, after the free Firecrawl credits are used up | Make a free Firecrawl account (`deepend key firecrawl`), or wait for next month's credits. |
| Course sites with a sign-in | deepend cannot read them in this version. | Save the transcripts or files into one folder. Then run `deepend add <that folder>`. |
## Responsible use

deepend is a study tool for content that you already have access to.

1. Follow the terms of each platform that you use it with. The MIT license covers the deepend code only. It gives no rights to any course content.
2. Keep all course text, transcripts, and summaries private. Do not share or publish them.
3. deepend never uploads course content. `deepend publish` pushes only your own project folder.
4. Check your project code before you make a repository public. It can contain code from the instructor.

## Files

```
~/deepend/                          the library: one folder for each course
  <course>/                         a course folder (made by /deepend:add)
    projects/<project>/             where you build each project
    kb/                             your notes: one file for each concept
    progress.md, review.md          progress and review list (always written)
    learner.md, style.md            your details and the writing rules
    config.json                     settings for this course
    tools/                          your own scripts (never overwritten)
    .deepend/                       the course data: course.json, lectures/, projects.json, state.json,
                                    exports/, notion/ (use the MCP tools, do not edit by hand)
    .deepend-workspace              marks the folder as a course folder
    .claude/settings.json           the status line

~/.deepend/                         shared by all your course folders
  runtime/                          the plugin's Python environment
  learner.md                        your details, copied into each new course folder
```

An older deepend kept many courses in one folder (`courses/<course>/`, `build/<course>/<project>/`). `deepend library split` gives each of those courses its own folder. Nothing is deleted.

## Tests

deepend has 3 levels of tests:

1. **Code tests (no cost).** Run `pip install -e ".[dev]"` and then `pytest`. They use the mock backend, and a fake yt-dlp, so they need no network.
2. **Tutor evals (about $1).** Run `claude plugin eval . --model sonnet --judge-model sonnet --ablation none --no-publish` from the plugin folder. Each case sends one learner message to the tutor, with fake deepend tools, and checks the reply. See [evals/README.md](../evals/README.md).
3. **User test (about $25).** `bash usertest/suite.sh <course>` runs 10 sessions with 5 simulated learners on a real course, with a judge and a mastery task at the end. See [usertest/README.md](../usertest/README.md). Run it before a release.
