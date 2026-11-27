"""Run `claude -p` as a child process and read its stream-json output.

Set USERTEST_CLAUDE to another program (for example usertest/fake_claude.py) to run without model calls.
"""
import asyncio
import json
import os
import sys
from dataclasses import dataclass, field

DEFAULT_TIMEOUT_S = 900


class ClaudeError(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Reply:
    text: str
    session: str | None
    cost: float = 0.0
    usage: dict = field(default_factory=dict)
    tools: list = field(default_factory=list)   # short strings, for example "Bash: deepend check ..."
    turns: int | None = None
    seconds: float = 0.0


def claude_cmd():
    custom = os.environ.get("USERTEST_CLAUDE")
    if not custom:
        return ["claude"]
    if custom.endswith(".py"):
        return [sys.executable, custom]
    return [custom]


def _tool_line(block):
    name = block.get("name", "?")
    inp = block.get("input") or {}
    detail = inp.get("command") or inp.get("file_path") or inp.get("path") or inp.get("skill") or ""
    if not detail and inp:
        detail = json.dumps(inp, ensure_ascii=False)
    detail = " ".join(str(detail).split())
    return f"{name}: {detail[:120]}" if detail else name


def parse_stream(out: str) -> Reply:
    """The reply is every text block of the turn, in order: that is what the learner sees on screen.
    (The `result` field holds only the last block, which can be a one-line status after many tool calls.)"""
    text, session, cost, usage, tools, turns, err = "", None, 0.0, {}, [], None, None
    blocks = []
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        session = ev.get("session_id") or session
        if ev.get("type") == "assistant":
            for b in (ev.get("message") or {}).get("content") or []:
                if b.get("type") == "tool_use":
                    tools.append(_tool_line(b))
                elif b.get("type") == "text" and b.get("text", "").strip():
                    blocks.append(b["text"].strip())
        elif ev.get("type") == "result":
            text = (ev.get("result") or "").strip()
            cost = float(ev.get("total_cost_usd") or 0)
            usage = ev.get("usage") or {}
            turns = ev.get("num_turns")
            if ev.get("is_error"):
                err = text or ev.get("subtype") or "error"
    if err:
        raise ClaudeError(err)
    if text and (not blocks or text != blocks[-1]):
        blocks.append(text)
    if not blocks:
        raise ClaudeError("no result in claude output")
    return Reply(text="\n\n".join(blocks), session=session, cost=cost, usage=usage, tools=tools, turns=turns)


async def ask(prompt, *, flags, cwd, env, session=None, timeout=DEFAULT_TIMEOUT_S, log_path=None) -> Reply:
    """One turn. The prompt goes in on stdin, so text that starts with '-' or '/' is safe.
    The output is read line by line (and copied to log_path), so a call that hangs still shows its last steps."""
    args = [*claude_cmd(), "-p", "--output-format", "stream-json", "--verbose", *flags]
    if session:
        args += ["--resume", session]
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    proc = await asyncio.create_subprocess_exec(
        *args, cwd=str(cwd), env=env, limit=16 * 1024 * 1024,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    proc.stdin.write(prompt.encode())
    await proc.stdin.drain()
    proc.stdin.close()
    lines = []
    log = open(log_path, "a") if log_path else None

    async def read_all():
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            s = line.decode(errors="replace")
            lines.append(s)
            if log:
                log.write(s)
                log.flush()
        return await proc.stderr.read()

    try:
        err = await asyncio.wait_for(read_all(), timeout)
        await proc.wait()
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        partial = parse_partial("".join(lines))
        raise ClaudeError(f"claude did not answer in {timeout} s. Last steps: {partial}") from None
    finally:
        if log:
            log.close()
    out_s = "".join(lines)
    try:
        reply = parse_stream(out_s)
    except ClaudeError as e:
        tail = err.decode(errors="replace").strip()[-600:]
        raise ClaudeError(f"{e} (exit {proc.returncode}). stderr: {tail}") from None
    reply.seconds = round(loop.time() - t0, 1)
    return reply


def parse_partial(out: str) -> str:
    """The tool calls and the last text of an unfinished turn, in one line."""
    tools, text = [], ""
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "assistant":
            for b in (ev.get("message") or {}).get("content") or []:
                if b.get("type") == "tool_use":
                    tools.append(_tool_line(b))
                elif b.get("type") == "text":
                    text = b.get("text", "")
    return ("; ".join(tools[-5:]) or "no tool calls") + (f" | last text: {text[:150]}" if text else "")


class Ledger:
    """Adds up the cost of every call and stops the run at the budget."""

    def __init__(self, budget_usd: float):
        self.budget = budget_usd
        self.spent = 0.0

    def add(self, cost):
        self.spent = round(self.spent + (cost or 0.0), 4)

    def check(self):
        if self.budget and self.spent >= self.budget:
            raise BudgetExceeded(f"budget ${self.budget:.2f} reached (spent ${self.spent:.2f})")
