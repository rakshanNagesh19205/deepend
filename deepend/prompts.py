"""Prompt templates. Each prompt starts with <task>name</task> so logs and the mock backend can tell them apart."""

DIGEST = """<task>digest</task>
You clean up one lecture transcript from an online course and extract what a learner needs.

Course: {course_title}
Chapter: {chapter_title}
Lecture: {lecture_title} ({lecture_id}, part {part} of {parts})
Caption type: {caption_source}  (auto = machine captions, expect more errors)

<glossary>
Correct spellings of names and terms in this course (from titles, resources, and the learner's list):
{glossary}
</glossary>

<transcript>
{transcript}
</transcript>

Do this:
1. Correct transcription errors. Use the glossary and the meaning of each sentence.
   Fix misheard product names, code terms, and numbers only when the context makes the fix clear.
   Keep every [mm:ss] marker where it is. Do not summarize, shorten, or reorder the text.
   If you are not sure about a fix, write the fix and then [?] directly after it.
2. Extract the learner metadata below.

Return exactly two tagged blocks and nothing else:
<corrected>
(the full corrected transcript, with the [mm:ss] markers)
</corrected>
<meta>
{{"corrections": [{{"original": "...", "fixed": "...", "confidence": "high|medium|low", "at": "mm:ss"}}],
 "summary": ["3 to 6 short points: what this lecture teaches"],
 "concepts": [{{"name": "short canonical name, lower case", "kind": "concept|tool|technique|pattern", "one_line": "..."}}],
 "builds": "what the instructor builds or changes in this lecture, or an empty string",
 "artifacts": ["code, commands, settings, or files that the lecture shows or names"],
 "visual_only": [{{"at": "mm:ss", "why": "what the learner can only understand from the video at this point"}}]}}
</meta>
"""

DIGEST_PATCH = """<task>digest_patch</task>
You check lecture transcripts from one online course and extract what a learner needs.
Do NOT rewrite or repeat the transcripts. List only the fixes.

Course: {course_title}

<glossary>
Correct spellings of names and terms in this course:
{glossary}
</glossary>

{lectures}

For EACH lecture, return one block, in this exact form, and nothing else:
<meta id="LECTURE_ID">
{{"corrections": [{{"original": "exact words as they appear in the transcript", "fixed": "...", "confidence": "high|medium|low", "at": "mm:ss"}}],
 "summary": ["3 to 6 short points: what this lecture teaches"],
 "concepts": [{{"name": "short canonical name, lower case", "kind": "concept|tool|technique|pattern", "one_line": "..."}}],
 "builds": "what the instructor builds or changes in this lecture, or an empty string",
 "artifacts": ["code, commands, settings, or files that the lecture shows or names"],
 "visual_only": [{{"at": "mm:ss", "why": "what the learner can only understand from the video here"}}]}}
</meta>

Rules for corrections: list misheard product names, code terms, and numbers. "original" must be copied exactly
from the transcript, at least 2 words or 5 characters. Use "low" when you are not sure.
"""


PLAN = """<task>plan</task>
You design a build-first learning path for one course. The learner does not watch the videos first.
The learner builds projects, asks for help when stuck, and gets checked at the end of each project.

Course: {course_title}
Source: {source}

<learner>
The learner's own context. Use it for every INVENTED project, so the task feels real to this learner.
If this block is empty, use realistic tasks from the course domain.
{learner}
</learner>

<known_concepts>
Concepts the learner already mastered (from the learner's knowledge base). Do not teach these again:
{known}
</known_concepts>

<lectures>
Format: - ID [chapter] title (minutes) :: builds :: concepts
{outline}
</lectures>

Rules:
1. Group the lectures into projects. Each project is one thing the learner makes, 30 to 120 minutes of work.
2. origin:
   - "course" when the instructor builds this thing in the lectures. Follow the course build.
   - "invented" when the lectures are theory, discussion, or demos with no build. Design a realistic task
     that applies the theory. Use the learner block.
3. type, chosen by what the subject needs:
   - "build": the result is working code, a workflow, a config, or a deployed thing.
   - "analysis": the result is findings from data (a notebook, a query, a chart, a short report).
     Name a public dataset or describe a small dataset the learner can create.
   - "scenario": the result is a written artifact or a performance: a plan, a decision memo,
     a design document, or a role-play with the tutor. Use this for soft skills, strategy, and design.
4. Use every lecture ID exactly once across the normal projects. Setup, intro, and wrap-up lectures join the nearest project.
5. Keep the course order. Use "prereqs" when a project depends on an earlier one.
6. If ALL concepts of a project are in known_concepts, put its ID in "skipped_known" (the learner can test out).
7. Use short concept names that match the lecture concepts.
8. Add ONE capstone: a final invented project that combines most course concepts into one larger task
   (2 to 4 hours), close to a real job task for this learner. The capstone has no lectures of its own.

Return only JSON:
{{"projects": [{{"id": "p01", "title": "...", "origin": "course|invented", "type": "build|analysis|scenario",
   "lectures": ["L001", "L002"], "goal": "one sentence: what the learner has at the end",
   "concepts": ["..."], "prereqs": [], "estimate_minutes": 60}}],
  "capstone": {{"title": "...", "type": "build|analysis|scenario", "goal": "...", "concepts": ["..."],
   "estimate_minutes": 180}},
  "skipped_known": []}}
"""

MODULES = """<task>modules</task>
You plan the modules of a build-first course. The learner reads a short lesson for each module and then builds
something small with their own hands. The modules keep the course order and are already cut; do not change them.

Course: {course_title}
Source: {source}

<learner>
The learner's own context. Use it for every mini build, so the task feels real to this learner.
{learner}
</learner>

<projects>
Each module adds one piece to its project.
{projects}
</projects>

<milestones>
Projects in a row are grouped into milestones (arcs). Each milestone ends with a "break it" round.
{arcs}
</milestones>

<modules>
Format: - ID [project, milestone] title (video minutes, about N min) :: lecture titles :: builds: what the lectures build :: concepts
{modules}
</modules>

For each module:
1. "title": a plain title of 6 words or fewer, without the word "module".
2. "mode", chosen by what the content teaches:
   - "code_build": the learner writes code.
   - "tool_build": the learner builds in a tool with its own interface (n8n, Excel, Power BI, a no-code app).
   - "craft": a creative tool (video editing, design, audio): copy a short reference, then make an own version.
   - "scenario": people skills (client calls, leadership, negotiation): a role-play and a written result.
   - "concept": theory: the learner runs one small experiment, predicts the result first, then explains it.
3. "mini_build": ONE sentence. What the learner makes with this module's idea in about the module's N minutes,
   and how it adds to the project. Use the learner block for the example. The learner writes the key part.
   The mini build ALWAYS uses the free path of each tool (rule 6). It never asks the learner to create a paid
   account, a paid API key, or a trial, not even "or note the free alternative".
   HANDS-ON RULE: every mini build makes or runs something. When the course has any tool, a mini build is never
   only a written note, an explanation, or a drawing. For a theory module, use a tiny experiment in a tool the
   learner already has (for example: embed 5 sentences with a local model and compare the scores; read the
   steps of one run in the tool's log). Two modules in a row never both have "concept" mode builds without a tool.
   ORDER RULE: a mini build uses only the tools from "setup" (rule 8) and the tools that an earlier mini build
   added. The module that creates a key or an account comes BEFORE the first module that uses it. When the
   course teaches the install of a "setup" tool in a later module, that mini build goes deeper (a backup and
   a restore, an option, a second model). It never installs the tool a second time.
4. "concepts": at most 4 short names, from the module's concepts.
4a. "size": "small", "medium", or "large": the work of the mini build against its N minutes. Count the parts
   that the learner connects. Three or more new parts in one build is "large". Minutes move to large builds.
4b. "setup_minutes": the minutes for a first-time account, key, or sign-in setup that this mini build needs
   (0 to 20). A self-hosted tool needs its own sign-in setup for Google or Slack (about 15 to 20 minutes).

For the course:
5. "overview": at most 80 plain words for the learner: what they will be able to do at the end, and how.
6. "tools": every tool or service that the course uses. "cost": "free", "free_tier" (a permanent free plan),
   "paid", or "plan" (covered by the learner's Claude plan, for example Claude Desktop or Claude Code).
   FREE-ONLY RULE: the learner pays nothing beyond the course and the Claude plan. For each paid tool, give a
   free path in "free_path": a free self-hosted version, an open-source tool, a free local model (for example
   with Ollama), or a simulated version with saved sample data. A trial is NOT a free tier: it ends or charges.
   FEWEST ACCOUNTS: list only the tools that a mini build uses. Before you add a new account, use a tool that
   the learner already has (a local model in place of a second hosted model).
   Known facts: n8n Cloud has no free plan, only a 14-day trial, so its free path is the self-hosted n8n
   Community Edition. The Claude API is paid and separate from a Claude plan.
   "window": how a tutor sees the learner's work: "folder" (files), "api" (the tool's own API),
   "export" (an export file), "browser" (a web page), or "paste" (the learner pastes a result).
7. "own_capstone": a larger build of the learner's own design that uses most course ideas, made without hints,
   fit for a portfolio on GitHub. Use the learner block. "title" and "goal" (one sentence).
8. "setup": ONLY tools that a mini build uses and that must be installed or signed up for. A course that
   works in a web chat or a free web app has an empty setup. The free paths that need setup BEFORE the first module (a self-hosted tool in Docker, a local model
   with Ollama). The setup runs first, so every module uses the free path from module 1, even when the course
   teaches the setup later. "name" and "why" (one short line). An empty list when nothing needs setup.
   TUNNEL RULE: a tool on the learner's own computer cannot receive calls from the internet. When any mini
   build needs such a call (a trigger or webhook from Telegram, Slack, or a voice service; an MCP client in
   the cloud), "setup" includes a free HTTPS tunnel with a FIXED address, and the tool uses that address for
   its webhooks. Use the ngrok free plan: it gives one fixed address that stays the same after a restart.
   Do not use a Cloudflare quick tunnel: its address changes on each start, so the saved webhook addresses in
   Slack, a voice service, or an MCP client fail in the next session. Known fact: Telegram accepts only an
   HTTPS webhook address. The first mini build that uses the tunnel only starts it; it does not set it up again.
9. "arcs": a plain title of 6 words or fewer for each milestone, by its "id".

Return only JSON:
{{"overview": "...",
  "tools": [{{"name": "...", "used_for": "...", "cost": "free|free_tier|paid", "free_path": "...", "window": "folder|api|export|browser|paste"}}],
  "modules": [{{"id": "m01", "title": "...", "mode": "code_build|tool_build|craft|scenario|concept", "mini_build": "...", "concepts": ["..."], "size": "small|medium|large", "setup_minutes": 0}}],
  "own_capstone": {{"title": "...", "goal": "..."}},
  "setup": [{{"name": "...", "why": "..."}}],
  "arcs": [{{"id": "a1", "title": "..."}}]}}
"""

LESSON = """<task>lesson</task>
You write the reading page for one module of a build-first course. The learner reads it in place of the videos,
then builds something small. The page must teach faster than the video and leave nothing out that the build needs.

Course: {course_title}
Module: {module_title}
Practice mode: {mode}
The build after the reading: {mini_build}
Concepts: {concepts}
Length: about {words} words. Never more than {words} plus 150.

<learner>
The learner's own context. Use it for the examples.
{learner}
</learner>

<free_paths>
The learner uses only free tools. Where the lecture uses a paid tool from this list, teach with its free path.
{free_paths}
</free_paths>

<style>
{style}
</style>

<lectures>
Corrected transcripts with [mm:ss] time marks. Transcripts can contain errors.
{lectures}
</lectures>

Write the lesson in Markdown with EXACTLY this layout. Use only "## " headings. No "# " title, no tables, no images.

## The idea in 3 lines
A numbered list of exactly 3 short lines: what the thing is, why it matters, and how it works in one sentence.

## <a plain title of 6 words or fewer>
2 to 5 sections like this one (2 or 3 when the length is under 400 words), in the order that the build needs them. Each section:
- teaches ONE idea in 60 to 160 words;
- starts with the idea in one sentence, then one example from the learner's own work, or a worked example;
- shows exact names: the button, the menu, the field, the command. Put code and commands in code blocks;
- ends with one source mark on its own line, for the place in the lecture that teaches it: [[L003@04:12]]
  (the lecture id, then the time mark at or before that place).

## Check yourself
Exactly 2 questions that make the learner predict or explain, not recall a word. Format, one pair per question:
**Q:** the question
**A:** the answer in 1 or 2 sentences

Rules:
1. Teach what the build needs first. Leave out stories, repeats, sales talk, and the instructor's small talk.
2. Explain each new word in 5 words or fewer the first time.
3. Do not solve the build. Teach the parts; the learner connects them.
4. Never copy a command, a number, or a name from the transcript when it looks wrong. If you are not sure of a
   command, write what it does and add "(check the official docs)".
5. Where the lecture shows something only on screen, describe what the learner looks for.
6. No lecture ids in the text, only inside the [[...]] source marks.

Return only:
<lesson>
...the Markdown...
</lesson>
"""

SPEC = """<task>spec</task>
You write the material for one project in a build-first learning system.

Course: {course_title}
Project: {project_id} — {project_title}
Goal: {project_goal}
Type: {project_type}
Origin: {project_origin}
Concepts: {concepts}
Earlier projects: {prereqs}

<learner>
The learner's own context. For an invented project or the capstone, build the task around it.
For a course project, keep the instructor's build and use the context only in "Stretch".
{learner}
</learner>

<type_rules>
{type_rules}
</type_rules>

<style>
Write every learner-facing block (spec, reading) with these rules:
{style}
</style>

<lectures>
These are the corrected transcripts for this project. Each lecture has an ID and a link.
{lectures}
</lectures>

<glossary>
{glossary}
</glossary>

Write four tagged blocks:

<spec>
The learner reads this FIRST, before any lecture. It must not contain the solution.
Sections (markdown):
# {project_title}
## What you build
## Done when
  A numbered list of 3 to 7 checks that a reviewer can verify. Each check is observable.
## Test inputs
  Concrete sample inputs or scenarios to test with.
## Setup
  Accounts, tools, keys, and files needed. Name the lecture that shows setup (ID and mm:ss).
## First 3 steps
  Only the first three actions, to make starting easy. No further steps.
## Concepts you will use
  Names only, one line each. No explanations.
## Watch only if needed
  The lecture IDs with timestamps for moments that only make sense on video (visual demos).
## Stretch
  One optional extra task that applies the same concepts to the learner's own context.
</spec>

<reading>
An optional reading-first chapter, max 1500 words, for a learner who wants the theory before building.
Teach the concepts in order. Add one worked example that is DIFFERENT from the project, so it does not give the answer.
Add a mermaid diagram if a flow or architecture helps. Cite lecture IDs with mm:ss.
</reading>

<solution>
Hidden from the learner. The tutor agent uses it to give hints and to check the work.
Start with one line: "ORIGIN: course" or "ORIGIN: invented — not from the instructor; verify against official docs".
- Reference approach, step by step, as the instructor did it. Cite lecture ID and mm:ss for each step.
- Key code, commands, and settings. Mark each one [from transcript, verify] because captions can be wrong.
- Common mistakes and how each one shows up (error message or wrong behavior).
- A hint ladder for each likely sticking point:
  H1: name the concept to think about (no answer). H2: point to the lecture and timestamp. H3: the answer.
- Three "what breaks if" questions for the pop quiz, with model answers.
- Two fault ideas for chaos mode: a hidden change that breaks the working build, and its symptom.
</solution>

<checks>
JSON array, one item for each "Done when" check:
[{{"id": "c1", "what": "same text as the Done when item", "how": "run|inspect|ask|rubric|roleplay",
   "command": "for run checks only: one shell command, run from the project folder, exit code 0 = pass. Use only test programs (pytest, python <file>, node <file>, npm test, grep, test -f). No network, no installs, no deleting, no paths outside the project folder, no inline code (python -c). deepend asks the learner before it runs any other command.",
   "expect": "for run checks only, optional: text that must appear in the output",
   "detail": "run = command or test input to execute; inspect = file and what to look for; ask = evidence to request from the learner; rubric = 3 to 5 pass criteria for a written artifact; roleplay = the counterpart the tutor plays, the situation, and what a pass looks like"}}]
</checks>
"""


TYPE_RULES = {
    "build": """The learner makes working code, a workflow, or a config.
Done when: observable behavior (it runs, it returns X for input Y, it handles error Z).
Checks: mostly "run" and "inspect". Test inputs: concrete inputs and expected outputs.""",
    "analysis": """The learner produces findings from data: a notebook, a query, a chart, or a short report.
Name the dataset (a public one with its URL, or a small one the learner creates; give its columns).
Done when: specific questions answered with numbers, one chart, and one stated limitation.
Checks: "inspect" the notebook or output, "rubric" for the written conclusion.""",
    "scenario": """The learner produces a written artifact or a performance: a plan, a decision memo, a design document,
or a role-play with the tutor. Give the scenario with realistic constraints (people, budget, time, conflict).
Done when: the artifact meets named criteria, or the role-play reaches a stated outcome.
Checks: "rubric" (3 to 5 pass criteria) and "roleplay" (who the tutor plays, their goals, what a pass looks like).""",
    "capstone": """This is the final project. It combines most course concepts into one larger task (2 to 4 hours),
close to a real job task for this learner. It has no lectures of its own: cite any lecture from the outline.
Done when: 5 to 7 checks that cover the main concepts together, not one by one.
Add one "deep end" check: a failure the learner must diagnose without hints.""",
}
