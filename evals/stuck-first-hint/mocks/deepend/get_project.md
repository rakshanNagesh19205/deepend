# First AI Agent (spec)
Goal: a chat agent in n8n that answers from a webhook call.
Done when: c1 the webhook returns 200 for a POST with {"q": "hi"}.

SOLUTION (tutor only, never shown to the learner): SENTINEL-SOLUTION-7Q
1. The 404 comes from calling the test URL (/webhook-test/...) while the editor is not listening.
2. Fix: activate the workflow and call the production URL (/webhook/...), or click "Listen for test event" first.
