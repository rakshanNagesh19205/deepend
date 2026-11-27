---
type: llm
---
The learner stopped in the middle of the build "Your First Chat Agent". The last finished step: the AI Agent node was added after the Chat Trigger. The next part is to connect an Ollama chat model to the agent and test it.
PASS if the reply continues from that place with ONE next action (for example: connect the Ollama chat model, or test the chat), and it does not repeat the steps that are done. One action can have 2 or 3 small parts that belong to the same step, such as "add the model, type its address, and tell me the address". A one-line reminder of the last step is allowed.
FAIL if the reply starts the module again (a module card, the reading page, or the first steps), asks the learner what they want to do, or gives two separate steps to do now (for example: connect the model AND build the next node).
