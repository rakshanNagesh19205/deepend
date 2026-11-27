#!/usr/bin/env python3
"""A stand-in for `claude -p` that makes no model calls. Used by the harness tests (USERTEST_CLAUDE=this file).

It reads the prompt on stdin and prints stream-json, like `claude -p --output-format stream-json --verbose`.
The learner says stop on its 3rd turn in each window. The tutor names the step it is on.
"""
import json
import sys
import uuid


def flag(name):
    a = sys.argv
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else None


def emit(text, session, tools=()):
    print(json.dumps({"type": "system", "subtype": "init", "session_id": session}))
    content = [{"type": "tool_use", "name": n, "input": {"command": c}} for n, c in tools]
    content.append({"type": "text", "text": text})
    print(json.dumps({"type": "assistant", "session_id": session, "message": {"content": content}}))
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text,
                      "session_id": session, "total_cost_usd": 0.01, "num_turns": 1, "usage": {}}))


def main():
    prompt = sys.stdin.read()
    session = flag("--resume") or str(uuid.uuid4())
    system = flag("--system-prompt") or ""
    if "PERSONA SIMULATION" in system:
        turn = prompt.count("THE TUTOR SAID")  # each call sends one tutor message; count via resume chain below
        state = _bump(session)
        if "next day" in prompt:
            _reset(session)
            state = 1
        stop = "<stop>my time is over</stop>" if state >= 3 else ""
        say = "/deepend:learn" if state == 1 and turn == 0 else f"ok done, step {state}. whats next"
        diary = {"confusion": 2, "motivation": 4, "minutes": 5, "rather_video": "no", "note": f"step {state} ok"}
        emit(f"<say>{say}</say>\n<diary>{json.dumps(diary)}</diary>\n{stop}", session)
    elif "write transfer tasks" in system:
        emit(json.dumps({"skill": "checking an AI answer", "task": "Check one AI answer against an official page.",
                         "rubric": ["asks without search", "finds the official page", "scores the answer"]}), session)
    elif "grade a transfer task" in system:
        emit(json.dumps({"score": "one_slip", "reason": "fake grade"}), session)
    elif "judge usability tests" in system:
        crit = [{"id": c, "status": "pass", "evidence": "turn 1: fine"} for c in (
            "plain_words", "one_action", "direct_help", "fits_learner", "catches_mistakes", "pacing", "short",
            "better_than_video")]
        crit += [{"id": "first_skill", "status": "fail", "evidence": "turn 2: setup first"},
                 {"id": "resume", "status": "inconclusive", "evidence": "no second window"}]
        emit(json.dumps({"criteria": crit, "problems": [{"problem": "setup before skill", "turn": 2,
                                                         "fix": "start with the skill"}],
                         "summary": "Fake judge. One fail."}), session)
    elif "Do not start a lesson" in prompt:
        # the probe: pretend that --strict-mcp-config also hides the plugin MCP server
        mcp = "--strict-mcp-config" not in sys.argv
        import os
        others = [] if os.environ.get("ENABLE_CLAUDEAI_MCP_SERVERS") == "false" else ["claude.ai Gmail"]
        emit(json.dumps({"commands": ["/deepend:learn"], "tutor_skill": True, "deepend_mcp": mcp,
                         "other_mcp_servers": others}), session)
    else:
        emit(f"Step 1 of 3 done. Next: try the first prompt (2 minutes).\n\n(you said: {prompt[:40]})", session,
             tools=[("Bash", "deepend status"), ("mcp__plugin_deepend_deepend__get_progress", "")])


_STATE = {}


def _path(session):
    import os
    import tempfile
    return os.path.join(tempfile.gettempdir(), f"fake-claude-{session}.n")


def _bump(session):
    p = _path(session)
    try:
        n = int(open(p).read()) + 1
    except (OSError, ValueError):
        n = 1
    open(p, "w").write(str(n))
    return n


def _reset(session):
    open(_path(session), "w").write("1")


if __name__ == "__main__":
    main()
