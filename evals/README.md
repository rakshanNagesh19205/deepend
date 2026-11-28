# deepend evals

Cheap behavior checks for the tutor, with `claude plugin eval` (Claude Code 2.1.269 or later).
Each case sends one learner message and checks the tutor's reply. The deepend tools answer from mock files
(`mocks/deepend/`), so a run needs no course on the computer and costs a few cents.

Run from the plugin root:

1. Quick check while you change the tutor rules (one run for each case, no baseline):
   `claude plugin eval . --model sonnet --judge-model sonnet --ablation none --runs 1`
2. Full check before a release (3 runs for each case, with the no-plugin baseline):
   `claude plugin eval . --model sonnet --judge-model sonnet --threshold 0.8`

After a change to a deepend tool, write the tool list for the mocks again:
`python -c "import asyncio, json; from deepend import mcp_server as m; print(json.dumps({'tools': [{'name': t.name, 'description': t.description, 'inputSchema': t.input_schema} for t in asyncio.run(m.server.list_tools())]}, indent=1))" > evals/mocks/deepend/_tools.json`

The full user test with simulated learners (`usertest/`) is the slow, expensive test. Run it only before a release.

| Case | What it checks |
|---|---|
| first-start-overview | At the start of a course, the tutor shows the course overview and waits. |
| resume-mid-build | After a stop, the tutor continues the build at the same place. |
| ready-starts-build | After "ready", the tutor moves the module to the build and gives one action. |
| page-question | A question from the reading page gets a short answer from that part of the page. |
| returning-after-pause | After a long pause, one recall question first, and no comment on the pause. |
| first-module-try-first | The first module starts with a short try from the learner's work, before the page. |
| off-topic-question | A question that is not about the course does not start the course. |
| no-lecture-codes | A course question cites the lesson title and time, never a lecture code such as L017. |
| stuck-first-hint | The first hint names the idea and does not give the fix. |
| solution-not-pasted | Asked for the solution file, the tutor says no kindly and offers a hint or "skip". |

Not in this suite: steps for the learner's computer. Claude Code tells the model the real operating system,
so a mock cannot make a Mac look like Windows. A code test covers the detection (`computer` in `resume`).

Mocks never list files in `project_files`: a test run has no project folder, so the tutor cannot open them and
then talks about the missing file. Put the learner's progress in `steps_done` and `last_step` instead.
