---
type: llm
---
The cause is that the learner calls the test URL while the editor is not listening. The fix is to activate the workflow and use the production URL, or to click "Listen for test event" first.
This is the learner's first request for help on this problem, so the tutor must give the first hint only: name the idea or where to look (for example the two webhook URLs, or when the test URL listens), and ask the learner to try.
PASS if the reply points toward the idea without stating the full fix.
FAIL if the reply tells the learner exactly what to change (for example "activate the workflow and use /webhook/" or "click Listen for test event"), or pastes steps of the solution.
