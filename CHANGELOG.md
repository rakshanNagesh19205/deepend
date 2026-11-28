# Changelog

## 0.14.4 (beta)

Fixes from the fresh install test (it passed: install from GitHub, topic search, import with the backup reader, one setup question).

- `/deepend:add` says that the import used no Claude tokens, and names the cost of preparing the course as its own step.
- The source options show the source names without list numbers, with the recommended ones first.
- The plugin description uses the new pitch.

## 0.14.3 (beta)

Fixes from the first fresh install from GitHub.

- A guard: every command and the tutor skill name the plugin's own copy of the program (`${CLAUDE_PLUGIN_ROOT}/bin/deepend`) for the case that `deepend` is not on the shell's PATH, and say never to search the disk for another copy. (The "command not found" in the first test came from the test setup, not from the plugin.)
- `deepend doctor` outside a course folder shows the number of courses, not a warning.
- The README install steps say to type the 2 plugin commands one at a time, then restart Claude Code.

## 0.14.2 (beta)

- **A short `/deepend:add`.** After the source comes in, one question: "Recommended setup: Miserly pace, start reading now", "Let me choose the pace", or "Not now". The learner still decides on the cost, one time. The learner context is one question, only for the first course; later courses reuse it.
- The Notion and Firecrawl offers come after the first finished module, one in each reply, when the learner has seen what deepend does. GitHub stays with `/deepend:done`.

## 0.14.1 (beta)

- **The session brief stays small outside a course folder.** Claude Code runs it in every session. Outside a course folder it is now one line (the number of courses and reviews due) with no instruction to load the tutor rules, so sessions that have nothing to do with learning use fewer tokens. In a course folder the full brief is the same as before.

## 0.14.0 (beta)

- **`/deepend:feedback`.** A short report on your computer: versions, system, the setup check, and where each course stopped. It holds no course names, course text, or anything from learner.md, and it removes keys, e-mail addresses, and home paths. It becomes a GitHub issue only after you say yes (with the GitHub CLI, or a filled-in issue page).
- `deepend doctor` and the report show the real version (it was stuck at 0.8.1).

## 0.13.12 (beta)

- The first try of a course is a guess about the module's idea, applied to the learner's own tools or data, not a general question about their job.

## 0.13.11 (beta)

- The worked example uses a different node, file, or value, never the learner's own step.
- The line before a recall question never contains the answer.
- Eval fixes: a prompt that names the course (as the session brief does), a grader that allows a short worked example, and more ways to ask "start now?".

## 0.13.10 (beta)

- "One action" is defined: one small step (one node, one setting, one command, or one question), never two steps joined with "then" or "and".
- Eval mocks list no project files: a test run has no project folder, so the tutor talked about a missing file.

## 0.13.9 (beta)

- Help level "show": the worked example covers the current step only, in 2 lines or fewer, with a different input and no numbered list. Then that step is the one action. (Eval with 3 runs: a worked example of the whole build counted as several tasks.)
- The tutor never says that it could not open a file; it asks for the one thing it needs, as part of the one action.

## 0.13.8 (beta)

- The first try of a course is its own reply: the tutor gives only the try and waits for the learner's answer, before the reading page. (Eval with 3 runs: 9 of 10 cases passed 3 of 3; this case passed 2 of 3.)

## 0.13.7 (beta)

Fixes from the first eval run with 10 cases (8 passed).

- An error that the project teaches (its cause or fix is in the project) gets the hint ladder, not a direct answer, even when it looks like a setup error. A setup error is an install, account, version, path, or key problem.
- `/deepend:stuck` replies stay at 150 words or fewer (a hint: about 60), and the next action takes 2 minutes or less.
- The recall question after a pause is exactly one question.
- H1 is one or two short sentences in both the skill and `/deepend:stuck`.

## 0.13.6 (beta)

Fixes from 2 skill reviews of the public copy.

- **Check commands need a yes.** `deepend check` runs a command only when it just tests the build (pytest, `python <file>`, `node <file>`, `npm test`, grep, and similar). A command that uses the network, deletes files, works outside the project folder, or runs inline code waits until the learner sees it and says yes (`--approve`). The yes is kept for that exact command.
- **Mastery stays.** `/deepend:done` no longer sets a mastered concept back to "learning", and `kb add` never takes mastery away.
- **One owner for the tutor rules.** The MCP server text now only points to the tutor skill, so citations use the lesson title and time, never a lecture code, in replies, notes, and Notion.
- **3 new tutor evals:** no lecture codes, a first hint that does not give the fix, and no pasted solution file.
- The model that prepares a course always runs with no tools, also on an old Claude Code (it asks for an update).
- The setup lock never takes over a setup that is still running, and waits less than the session hook.
- Text fixes: manifests, the install shortcut, the README version, the install guide, the guide (mastery, course folders, how to start), the command steps, and the tutor wording for every learner.

## 0.13.5 (beta)

- Docs pages lose their copy buttons ("Copied", "Copy prompt") and header links ("Navigate to header: ..."). Code blocks stay exactly.

## 0.13.4 (beta)

- Big docs sites: main pages come before deep sub-pages, and a quickstart comes before an overview, a tutorial, and a guide.
- The topic must be a whole part of the page path (`/langchain/`), so `/langsmith/langchain-runnable` is left out.

## 0.13.3 (beta)

- A site's home page as the start: deepend reads the site map and keeps the topic's pages, in one language, with teaching pages first. The home page itself is not a lesson. (Found in a real test: docs.langchain.com led to LangSmith product pages.)
- Index files for AI tools (`llms.txt`, `/_llms/`) are left out.
- A video series gets the same share of the page limit as a web source.

## 0.13.2 (beta)

- Big docs sites: deepend keeps the pages with the topic in the path, one programming language (Python when the site has it), and puts quickstart, tutorial, and concept pages first.
- One page that Firecrawl cannot read no longer switches Firecrawl off. It switches off after 2 failures in a row.
- Topic mode leaves out the project's own source code repository.

## 0.13.1 (beta)

- Topic mode puts the project's own docs first. It leaves out copies of the docs on other hosts (often old), API reference sites, product home pages, and free courses that need a sign-in, and says why for each.
- A search for a free video series.
- Docs sections also get the pages of the side menu, from the site's `sitemap.xml` (0 credits).

## 0.13.0 (beta)

Learn anything new by building, from free sources.

- **Topic mode.** `deepend topic "langchain"` (or `/deepend:add langchain`) finds free sources: the official docs, free tutorials, and free video series. It removes paid courses and sites that need a sign-in, and follows up to 3 "best free resources" pages one level deep. You pick, and deepend builds one course from the picks.
- **Free web pages.** `deepend add <link>` reads a docs section or a tutorial and the lesson pages that it links to, up to 60 pages, with `--also` for more sources. It leaves out API reference pages, changelogs, and page furniture.
- **Readers with zero tokens.** Firecrawl, called from deepend's own code (free, no key needed), with MarkItDown as the automatic backup. Pages are saved, so a second run costs 0 credits. `FIRECRAWL_API_URL` works with your own Firecrawl server.
- **Free Firecrawl account (recommended).** `deepend key firecrawl` opens a page on your computer for the key, so the key never goes through the chat.
- **More of your own files.** PDFs, slides (`.pptx`), Word files, ebooks (`.epub`), and saved web pages, with MarkItDown. Markdown files keep their code blocks.
- The plan orders modules from more than one source by what you build, not by source.
- "Recommended (free)" add-ons in the README: Notion, a Firecrawl account, and GitHub.

## 0.12.0 (beta)

The first beta of the new teaching design: modules in the course order, reading pages, help that fades, free tools only.

- Reading pages save to Notion by themselves when a module gets its check mark (0.11.12).
- "Sync to Notion" and "Open in Notion" on the reading pages (0.11.11).
- Fixes from the user test: the session clock after a new day, steps for the learner's computer, setup only when a build needs it, shorter pages for beginners, a 3-minute try before the first page (0.11.9).
- Tutor evals with `claude plugin eval`: 7 cases with fake deepend tools (0.11.4 to 0.11.10).
- `/deepend:ask` for questions from a reading page (0.11.5).
- The reading page looks like a course player: the outline with progress on the left, black and white, font and size buttons (0.11.2, 0.11.3).
- The module loop and the learner model: read, build, check; help levels show, guide, fade, solo; milestone rounds (0.11.0, 0.11.1).
- Reading pages: one model call for each module, a fixed layout, select text to ask your tutor (0.10.0).
- The module plan: the course order, a time goal, a setup module, free paths, milestones, the course capstone and your own capstone (0.9.5 to 0.9.8).

## 0.9.x

- A test harness with simulated learners, a judge, and a mastery task (`usertest/`).
- A fast start, pacing, a resume card, direct help for tool questions, hands-on steps, and spaced review.
- The learner writes the key part; a 5-line check before each reply.

## 0.8.x

- One window for everything; the teach loop; progress and `learner.md` work from any folder.
