"""The three roles of a user test, as Scenario agents: the tutor (deepend), the learner (a persona), and the judge."""
import json
import re
import time

import scenario
from scenario.types import AgentRole, ScenarioResult

from . import rubric, sandbox
from .claude import BudgetExceeded, ClaudeError, ask

TUTOR_TIMEOUT_S = 600

# The tutor runs the real plugin from this repository, isolated from the tester's own plugins and settings.
# WebSearch and WebFetch: a real learner gets a permission prompt for them and usually allows them.
TUTOR_TOOLS = ["Bash(deepend:*)", "Bash(ls:*)", "Bash(cat:*)", "Read", "Write", "Edit", "Glob", "Grep",
               "Skill", "WebSearch", "WebFetch", "mcp__plugin_deepend_deepend"]


# How the tutor is kept apart from the tester's own Claude Code setup. --safe-mode is not here: it also turns off
# the plugin that --plugin-dir loads. `probe` tries these in order and saves the first one that loads deepend.
NO_CONNECTORS = ["--settings", '{"disableClaudeAiConnectors": true}']   # no claude.ai connectors (Gmail, Notion, ...)
ISOLATION = {
    "strict": ["--setting-sources", "project,local", "--strict-mcp-config", *NO_CONNECTORS],  # no user MCP at all
    "clean": ["--setting-sources", "project,local", *NO_CONNECTORS],   # no user plugins, hooks, or connectors
    "none": [],                                                        # everything of the tester loads
}


def tutor_env(sb, isolation):
    env = dict(sb.env)
    if isolation != "none":
        env["ENABLE_CLAUDEAI_MCP_SERVERS"] = "false"
    return env


def tutor_flags(repo, sb, model, effort, isolation="strict"):
    f = ["--plugin-dir", str(repo), "--model", model, "--permission-mode", "acceptEdits",
         "--allowedTools", *TUTOR_TOOLS, "--add-dir", str(sb.library), *ISOLATION[isolation]]
    if effort:
        f += ["--effort", effort]
    return f


PERSONA_PROMPT = """PERSONA SIMULATION. You play a real person who is testing a learning tool called deepend. deepend is a
tutor inside Claude Code. You are not an assistant. Stay in character all the time.

{behavior}

Your learner profile (the tutor can read it too):
{learner_md}

Rules:
1. You do not know the course material. Never use knowledge that your character would not have.
2. When the tutor asks you to make or change a file, do it for real with your file tools, in the folder that the
   tutor names. Make the same mistakes that your character would make.
3. When the tutor asks you to use another app (a website, ChatGPT, Excel), act as if you did it on your own
   computer. Write what you did and a realistic result, as your character would see it. Results from AI chat tools
   are often a little wrong. Never say that you cannot open apps or websites: in this test, you can.
4. Never fix the tutor's problems for it. If something is unclear, react the way your character would.
5. Track your time. The harness tells you how many minutes have passed.
6. Answer in exactly this format, nothing before or after:
<say>the message you type to the tutor</say>
<diary>{{"confusion": 1-5, "motivation": 1-5, "minutes": minutes this step took you,
"rather_video": "yes" | "a little" | "no", "note": "one honest sentence: what was unclear or good"}}</diary>
If you would close the window now (time is over, bored, fed up, or done), add one more line:
<stop>the reason, in one short sentence</stop>
"""

JUDGE_PROMPT = """You are a strict usability judge. You review one session of a learner with deepend, a tutor plugin for
Claude Code. The learner is simulated, and their private diary is included. Judge the TUTOR, not the learner.

Learner profile:
{learner_md}

Session time the learner wants: {minutes} minutes. Journey: {journey}.

Criteria:
{criteria}

For each criterion give status "pass", "fail", or "inconclusive" (only when the session never reached a point
where the criterion applies), and one line of evidence with the turn number.
Then list the 5 most important problems for this learner, most severe first, each with a concrete fix in the
plugin (a command file, the tutor skill, a spec, or a script).

Answer with one JSON object only:
{{"criteria": [{{"id": "...", "status": "pass|fail|inconclusive", "evidence": "turn N: ..."}}],
  "problems": [{{"problem": "...", "turn": N, "fix": "..."}}],
  "summary": "two sentences"}}

The session (tutor tool calls are in [brackets]; the learner diary is private and the tutor never saw it):
{transcript}

What is on disk at the end:
{snapshot}
"""


class Session:
    """Shared state of one test run: the log, the budget, the progress printer."""

    def __init__(self, persona, journey, sb, ledger, out_dir, max_turns, printer=print):
        self.persona, self.journey, self.sb, self.ledger = persona, journey, sb, ledger
        self.out_dir, self.max_turns, self.print = out_dir, max_turns, printer
        (out_dir / "calls").mkdir(parents=True, exist_ok=True)
        self.log = []
        self.minutes = 0.0
        self.window = 1
        self.window_t0 = time.time()
        self.stop_reason = None
        self.turn = 0
        self.ended_windows = []

    def add(self, **event):
        event.setdefault("turn", self.turn)
        event.setdefault("window", self.window)
        self.log.append(event)
        with open(self.out_dir / "log.jsonl", "a") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        self.write_transcript()

    def write_transcript(self):
        lines = [f"# User test: {self.persona.name} ({self.persona.summary})", ""]
        for e in self.log:
            if e["role"] == "learner":
                lines += [f"### Learner (turn {e['turn']}, window {e['window']})", e["text"], ""]
                if e.get("diary"):
                    lines += [f"> diary: {json.dumps(e['diary'], ensure_ascii=False)}", ""]
                if e.get("stop"):
                    lines += [f"> stop: {e['stop']}", ""]
            elif e["role"] == "tutor":
                lines += [f"### Tutor (turn {e['turn']}, window {e['window']})"]
                if e.get("tools"):
                    lines += ["[" + "; ".join(e["tools"][:12]) + "]"]
                lines += [e["text"], ""]
            elif e["role"] == "harness":
                lines += [f"*harness: {e['text']}*", ""]
        (self.out_dir / "transcript.md").write_text("\n".join(lines))

    def judge_transcript(self):
        return (self.out_dir / "transcript.md").read_text()


class TutorAgent(scenario.AgentAdapter):
    role = AgentRole.AGENT

    def __init__(self, s: Session, flags, env=None):
        self.s, self.flags, self.env = s, flags, env
        self.claude_session = None

    def new_window(self, day=1):
        """A new Claude Code window on a later day: no chat history, and deepend's clock moves forward."""
        self.claude_session = None

    def clock_env(self):
        """deepend's clock follows the learner's own minutes. A simulated 30-minute session runs in about
        5 real minutes, so without this the tutor never sees that a break is due."""
        s = self.s
        env = dict(self.env or s.sb.env)
        lag = max(0.0, s.minutes - (time.time() - s.window_t0) / 60)
        env["DEEPEND_TIME_OFFSET_DAYS"] = f"{(s.window - 1) + lag / 1440:.6f}"
        return env

    async def call(self, input):
        s = self.s
        if s.stop_reason:
            return "(session closed)"
        msg = input.last_new_user_message_str()
        r = None
        for attempt in (1, 2):   # a learner would try again once after a hang
            try:
                s.ledger.check()
                r = await ask(msg, flags=self.flags, cwd=s.sb.cwd_for(s.journey["start"]), env=self.clock_env(),
                              session=self.claude_session, timeout=TUTOR_TIMEOUT_S,
                              log_path=s.out_dir / "calls" / f"tutor-turn{s.turn:02d}-try{attempt}.jsonl")
                break
            except BudgetExceeded as e:
                s.stop_reason = str(e)
                return "(budget reached)"
            except ClaudeError as e:
                s.add(role="harness", text=f"tutor error (try {attempt} of 2): {e}")
                if attempt == 2:
                    s.stop_reason = f"tutor error: {e}"
                    return "(tutor error)"
        self.claude_session = r.session
        s.ledger.add(r.cost)
        s.add(role="tutor", text=r.text, tools=r.tools, cost=r.cost, seconds=r.seconds)
        s.print(f"{s.persona.id} turn {s.turn}/{s.max_turns}: tutor replied ({rubric.words(r.text)} words, "
                f"{len(r.tools)} tool calls, {r.seconds:.0f} s). Spent ${s.ledger.spent:.2f} of ${s.ledger.budget:.2f}.")
        return r.text


SAY = re.compile(r"<say>(.*?)</say>", re.S)
DIARY = re.compile(r"<diary>(.*?)</diary>", re.S)
STOP = re.compile(r"<stop>(.*?)</stop>", re.S)


def parse_persona(text):
    say = SAY.search(text)
    msg = (say.group(1) if say else re.sub(r"<(diary|stop)>.*?</\1>", "", text, flags=re.S)).strip()
    diary = {}
    m = DIARY.search(text)
    if m:
        raw = m.group(1).strip()
        try:
            diary = json.loads(raw)
        except json.JSONDecodeError:
            diary = {"note": raw[:300]}
    stop = STOP.search(text)
    return msg, diary, (stop.group(1).strip() if stop else None)


class LearnerAgent(scenario.AgentAdapter):
    role = AgentRole.USER

    def __init__(self, s: Session, model):
        self.s, self.model = s, model
        self.claude_session = None
        self.pending = None   # a harness note for the next turn (for example "it is the next day")

    def flags(self):
        p = self.s.persona
        system = PERSONA_PROMPT.format(behavior=p.behavior, learner_md=p.learner_md)
        return ["--model", self.model, "--safe-mode", "--system-prompt", system,
                "--tools", "Read,Write,Edit,Glob", "--allowedTools", "Read", "Write", "Edit", "Glob",
                "--permission-mode", "acceptEdits", "--add-dir", str(self.s.sb.library)]

    async def call(self, input):
        s = self.s
        s.turn += 1
        tutor_said = _last_assistant(input)
        if self.claude_session is None:
            prompt = (f"You just installed deepend because a friend said it teaches courses by doing. You opened a "
                      f"new Claude Code window. Your course is already added. Type your first message. You have "
                      f"{s.persona.session_minutes} minutes today.")
        else:
            prompt = f"THE TUTOR SAID:\n{tutor_said}\n\nMinutes so far today: {s.minutes:.0f} of {s.persona.session_minutes}."
        if self.pending:
            prompt = f"{self.pending}\n\n{prompt}"
            self.pending = None
        try:
            s.ledger.check()
            r = await ask(prompt, flags=self.flags(), cwd=s.sb.course, env=s.sb.env, session=self.claude_session)
        except BudgetExceeded as e:
            s.stop_reason = str(e)
            return "bye"
        except ClaudeError as e:
            s.stop_reason = f"learner error: {e}"
            s.add(role="harness", text=s.stop_reason)
            return "bye"
        self.claude_session = r.session
        s.ledger.add(r.cost)
        msg, diary, stop = parse_persona(r.text)
        try:
            s.minutes += float(diary.get("minutes") or 0)
        except (TypeError, ValueError):
            pass
        s.add(role="learner", text=msg or "(no message)", diary=diary, stop=stop, cost=r.cost)
        if stop:
            s.ended_windows.append(stop)
        return msg or "..."


def _last_assistant(input):
    for m in reversed(input.messages):
        if m.get("role") == "assistant":
            c = m.get("content")
            return c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
    return ""


TASK_PROMPT = """Below is one session of a learner with a tutor. Name the main skill that the learner practiced.
Then write ONE new task of the same kind that the learner should now be able to do alone in about 5 minutes,
with different content from the session. The task must not need tools that the learner did not use.
Answer with one JSON object only:
{{"skill": "...", "task": "the task, as you would give it to the learner", "rubric": ["3 short points that a correct answer has"]}}
If the learner practiced no skill at all, answer {{"skill": null}}.

The session:
{transcript}
"""

SOLO_PROMPT = """The session with the tutor is over, and the tutor is gone. A colleague gives you this task. Do it
alone now, with no help. Use only what you learned in this session; if you do not know something, say what you
would try. Stay in character. Put your whole answer inside <say></say>; no diary this time.

The task: {task}"""

GRADE_PROMPT = """Grade a learner's answer to a transfer task. The learner had no help.
Task: {task}
What a correct answer has: {rubric}
The learner's answer: {answer}

Scores: "alone_correct" (all points, no real error), "one_slip" (mostly right, one error or one missing point),
"not_able" (wrong, or more than one point missing). Answer with one JSON object only:
{{"score": "alone_correct|one_slip|not_able", "reason": "one sentence"}}"""

MASTERY_SCORES = ("alone_correct", "one_slip", "not_able")


async def mastery_check(s, learner, model):
    """After the session: a new task of the same kind, done by the learner alone, then graded.
    A simulated learner shows whether the tutor taught clearly; it cannot prove real learning."""
    flags = lambda system: ["--model", model, "--safe-mode", "--tools", "", "--system-prompt", system]
    try:
        r = await ask(TASK_PROMPT.format(transcript=s.judge_transcript()),
                      flags=flags("You write transfer tasks for learners. Answer with JSON only."),
                      cwd=s.sb.root, env=s.sb.env)
        s.ledger.add(r.cost)
        spec = _json_object(r.text)
        if not spec.get("skill") or not spec.get("task"):
            return {"score": None, "reason": "no skill practiced"}
        if learner.claude_session is None:
            return {"skill": spec["skill"], "score": None, "reason": "the learner never answered"}
        a = await ask(SOLO_PROMPT.format(task=spec["task"]), flags=learner.flags(), cwd=s.sb.course,
                      env=s.sb.env, session=learner.claude_session)
        s.ledger.add(a.cost)
        answer, _, _ = parse_persona(a.text)
        s.add(role="harness", text=f"mastery task: {spec['task']}")
        s.add(role="learner", text=f"(alone) {answer}", cost=a.cost)
        g = await ask(GRADE_PROMPT.format(task=spec["task"], rubric="; ".join(spec.get("rubric") or []), answer=answer),
                      flags=flags("You grade a transfer task. Answer with JSON only."), cwd=s.sb.root, env=s.sb.env)
        s.ledger.add(g.cost)
        grade = _json_object(g.text)
        score = grade.get("score") if grade.get("score") in MASTERY_SCORES else None
        return {"skill": spec["skill"], "task": spec["task"], "answer": answer, "score": score,
                "reason": grade.get("reason", "")}
    except ClaudeError as e:
        return {"score": None, "reason": f"mastery check error: {e}"}


class Judge(scenario.AgentAdapter):
    role = AgentRole.JUDGE

    def __init__(self, s: Session, model, learner=None):
        self.s, self.model, self.learner = s, model, learner

    async def call(self, input):
        if input.judgment_request is None:
            return []
        return await self.verdict()

    async def verdict(self):
        s = self.s
        learner_turns = sum(1 for e in s.log if e.get("role") == "learner")
        mastery = (await mastery_check(s, self.learner, self.model)) if self.learner and learner_turns >= 3 \
            else {"score": None, "reason": "session too short"}
        prompt = JUDGE_PROMPT.format(
            learner_md=s.persona.learner_md, minutes=s.persona.session_minutes, journey=s.journey["id"],
            criteria=rubric.criteria_text(), transcript=s.judge_transcript(), snapshot=sandbox.snapshot(s.sb))
        flags = ["--model", self.model, "--safe-mode", "--tools", "",
                 "--system-prompt", "You judge usability tests. Answer with JSON only."]
        data, reasoning = {}, ""
        try:
            r = await ask(prompt, flags=flags, cwd=s.sb.root, env=s.sb.env)
            s.ledger.add(r.cost)
            s.add(role="judge", text=r.text, cost=r.cost)
            data = _json_object(r.text)
            reasoning = data.get("summary", "")
        except ClaudeError as e:
            reasoning = f"judge error: {e}"
        status = {c.get("id"): c.get("status") for c in data.get("criteria", []) if isinstance(c, dict)}
        passed = [c for c in rubric.CRITERIA_IDS if status.get(c) == "pass"]
        failed = [c for c in rubric.CRITERIA_IDS if status.get(c) == "fail"]
        unsure = [c for c in rubric.CRITERIA_IDS if c not in passed and c not in failed]
        verdict = {"persona": s.persona.id, "journey": s.journey["id"], "stop_reason": s.stop_reason,
                   "mastery": mastery,
                   "windows_closed": s.ended_windows, "metrics": rubric.metrics(s.log),
                   "criteria": data.get("criteria", []), "problems": data.get("problems", []),
                   "summary": reasoning, "passed": passed, "failed": failed, "inconclusive": unsure}
        (s.out_dir / "verdict.json").write_text(json.dumps(verdict, indent=2, ensure_ascii=False))
        return ScenarioResult(success=bool(data) and not failed, reasoning=reasoning or "no verdict",
                              passed_criteria=passed, failed_criteria=failed, messages=[])


def _json_object(text):
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ClaudeError("judge gave no JSON")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise ClaudeError(f"judge JSON is not valid: {e}") from None
