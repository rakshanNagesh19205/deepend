"""LLM backends.

claude-cli  Uses the Claude Code CLI in headless mode (claude -p). Uses your Claude plan. No API key.
api         Uses the Anthropic Python SDK. Needs ANTHROPIC_API_KEY (and optional ANTHROPIC_BASE_URL).
mock        Deterministic fake output, for tests.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time


class LLMError(RuntimeError):
    pass


class StopRun(RuntimeError):
    """Stop the whole run cleanly (not retried). The next run continues where this one stopped."""


class UsageLimit(StopRun):
    pass


class BudgetReached(StopRun):
    pass


class CallTimeout(StopRun):
    """One call took far too long (often near a usage limit). Stop cleanly instead of waiting."""


_LIMIT_RE = re.compile(r"usage limit|limit reached|hit your (?:usage |session |weekly )?limit|rate limit|"
                       r"resets? (?:at|in|on)\b|out of (?:usage|credits)", re.I)


def looks_like_limit(text: str) -> bool:
    return bool(_LIMIT_RE.search(text or ""))


class Backend:
    def __init__(self, cfg: dict):
        import threading
        self.cfg = cfg
        self.name = cfg["backend"]
        self.models = dict(cfg.get("models") or {"fast": "sonnet", "smart": "sonnet"})
        self.effort = dict(cfg.get("effort") or {})
        mc = cfg.get("max_calls_per_run") or 0
        self.max_calls = 15 if mc == "auto" else int(mc)   # "auto" is resolved by the caller
        self.calls = 0
        self.root = cfg.get("_root")
        self.job = cfg.get("_job", "prepare")
        self.last_usage: dict = {}
        self._lock = threading.Lock()
        self._tl = threading.local()

    def _take_call(self) -> int:
        with self._lock:
            if self.max_calls and self.calls >= self.max_calls:
                raise BudgetReached(f"reached max_calls_per_run ({self.max_calls})")
            self.calls += 1
            return self.calls

    def complete(self, prompt: str, tier: str = "fast", system: str = "", max_tokens: int = 16000) -> str:
        self._tl.n = self._take_call()   # this call's number, per thread
        model, effort = self.models[tier], self.effort.get(tier)
        last = None
        from . import status
        for attempt in range(3):
            try:
                with status.call(self.root, f"{self.job} call"):
                    out = self._complete(prompt, model, system, max_tokens, effort)
                if self.root and self.last_usage:
                    from .usage import log_call
                    log_call(self.root, self.job, model, self.last_usage)
                return out
            except StopRun:
                raise
            except LLMError as e:
                if looks_like_limit(str(e)):
                    raise UsageLimit(str(e)[:300])
                last = e
                time.sleep(3 * (attempt + 1))
        raise last

    def _complete(self, prompt, model, system, max_tokens, effort) -> str:
        raise NotImplementedError


CALL_TIMEOUT_S = int(os.environ.get("DEEPEND_CALL_TIMEOUT", "480"))   # one pipeline call; a normal one takes 1-3 minutes


MINIMAL_SYSTEM = ("You are a careful assistant inside a study tool. Follow the task exactly. "
                  "Return only the requested output format.")


class ClaudeCLI(Backend):
    # Each pipeline call must carry only the deepend prompt. Without these flags, `claude -p` also loads
    # the learner's own setup: user CLAUDE.md, plugins and their hooks, skills, MCP servers, and auto
    # memory. On a real Max setup this was about 247,000 extra input tokens on EVERY call.
    # Newest CLI first; on "unknown option" the next, older set is used, and the choice is remembered.
    _flag_sets = [
        ["--tools", "", "--no-session-persistence", "--safe-mode"],
        ["--tools", "", "--no-session-persistence", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
         "--disable-slash-commands", "--setting-sources", "project"],
        ["--tools", "", "--no-session-persistence"],
    ]   # no rung without --tools "": course text must never reach a model that can use tools
    _flag_index = 0
    _effort_ok = True

    def _complete(self, prompt, model, system, max_tokens, effort):
        exe = shutil.which("claude")
        if not exe:
            raise SystemExit("The 'claude' CLI is not installed. Install Claude Code, or set backend to 'api'.")
        base = [exe, "-p", "--output-format", "json", "--model", model]
        if effort and ClaudeCLI._effort_ok:
            base += ["--effort", effort]
        # Replace the large default coding-agent system prompt with a short one: this saves
        # thousands of input tokens on every pipeline call. No tools are needed for these calls.
        base += ["--system-prompt", system or MINIMAL_SYSTEM]
        env = {**os.environ, "CLAUDE_CODE_SAFE_MODE": "1"}
        while True:
            flags = ClaudeCLI._flag_sets[ClaudeCLI._flag_index]
            # Run outside the workspace so the tutor CLAUDE.md is not loaded into pipeline prompts.
            try:
                res = subprocess.run(base + flags, input=prompt, capture_output=True, text=True,
                                     timeout=CALL_TIMEOUT_S, cwd=tempfile.gettempdir(), env=env)
            except subprocess.TimeoutExpired:
                raise CallTimeout(f"Claude did not answer in {CALL_TIMEOUT_S // 60} minutes. This often happens near a "
                                  "usage limit. Everything finished so far is saved; run the same step again later.")
            err = (res.stderr or "").lower()
            if res.returncode != 0 and "unknown option" in err and "--effort" in err:
                ClaudeCLI._effort_ok = False   # older CLI: run again without --effort
                base = [x for x in base if x not in ("--effort", effort)]
                continue
            if (res.returncode != 0 and flags and "unknown option" in err
                    and ClaudeCLI._flag_index < len(ClaudeCLI._flag_sets) - 1):
                ClaudeCLI._flag_index += 1
                continue
            break
        if res.returncode != 0:
            msg = (res.stderr or "")[-1500:] + (res.stdout or "")[-500:]
            if looks_like_limit(msg):
                raise UsageLimit(msg.strip()[:300])
            if "unknown option" in msg and "--tools" in msg:
                raise LLMError("This Claude Code is too old for deepend (it has no --tools option). "
                               "Update Claude Code, then try again.")
            raise LLMError(f"claude CLI failed ({res.returncode}): {msg}")
        try:
            data = json.loads(res.stdout)
        except json.JSONDecodeError:
            return res.stdout
        self.last_usage = data.get("usage") or {}
        if data.get("is_error"):
            msg = str(data.get("result"))
            if looks_like_limit(msg):
                raise UsageLimit(msg[:300])
            raise LLMError(f"claude CLI error: {msg[:1500]}")
        return data.get("result", "")


class AnthropicAPI(Backend):
    def __init__(self, cfg):
        super().__init__(cfg)
        try:
            import anthropic
        except ImportError:
            raise SystemExit("Install the SDK first: pip install anthropic")
        self.client = anthropic.Anthropic()

    def _complete(self, prompt, model, system, max_tokens, effort):
        from .store import API_MODEL_IDS
        model = API_MODEL_IDS.get(model, model)
        try:
            kwargs = dict(model=model, max_tokens=max_tokens,
                          messages=[{"role": "user", "content": prompt}])
            if system:
                kwargs["system"] = system
            with self.client.messages.stream(**kwargs) as stream:
                msg = stream.get_final_message()
            u = msg.usage
            self.last_usage = {k: getattr(u, k, 0) or 0 for k in ("input_tokens", "output_tokens",
                               "cache_read_input_tokens", "cache_creation_input_tokens")}
            return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        except Exception as e:  # network, rate limit, overload
            if getattr(e, "status_code", None) == 429 and "quota" in str(e).lower():
                raise UsageLimit(str(e)[:300])
            raise LLMError(str(e))


class Mock(Backend):
    """Returns structurally valid output so the full pipeline can run offline."""

    def _complete(self, prompt, model, system, max_tokens, effort):
        if os.environ.get("DEEPEND_MOCK_LIMIT") and getattr(self._tl, "n", self.calls) > int(os.environ["DEEPEND_MOCK_LIMIT"]):
            raise LLMError("Claude usage limit reached. Your limit resets at 5pm.")
        task = re.search(r"<task>(\w+)</task>", prompt)
        task = task.group(1) if task else ""
        self.last_usage = {"input_tokens": len(prompt) // 4, "output_tokens": 300}
        if task == "digest_patch":
            out = []
            for lid, body in re.findall(r'<lecture id="(L\d+)"[^>]*>\n(.*?)\n</lecture>', prompt, re.S):
                corr = ([{"original": "and eight n", "fixed": "n8n", "confidence": "high", "at": "00:00"}]
                        if "and eight n" in body else [])
                meta = {"corrections": corr, "summary": ["Mock summary point."],
                        "concepts": [{"name": "webhook trigger", "kind": "concept", "one_line": "Starts a flow."}],
                        "builds": "A mock build step.", "artifacts": [], "visual_only": []}
                out.append(f'<meta id="{lid}">\n{json.dumps(meta)}\n</meta>')
            return "\n".join(out)
        if task == "digest":
            body = re.search(r"<transcript>\n?(.*?)\n?</transcript>", prompt, re.S)
            text = body.group(1) if body else ""
            text = text.replace("and eight n", "n8n")
            meta = {"corrections": [{"original": "and eight n", "fixed": "n8n", "confidence": "high", "at": "00:00"}]
                    if "and eight n" in (body.group(1) if body else "") else [],
                    "summary": ["Mock summary point."],
                    "concepts": [{"name": "webhook trigger", "kind": "concept", "one_line": "Starts a workflow from an HTTP call."}],
                    "builds": "A mock build step.", "artifacts": [], "visual_only": []}
            return f"<corrected>\n{text}\n</corrected>\n<meta>\n{json.dumps(meta)}\n</meta>"
        if task == "plan":
            ids = re.findall(r"^- (L\d{3}) ", prompt, re.M)
            half = max(1, len(ids) // 2)
            groups = [ids[:half], ids[half:]] if len(ids) > 1 else [ids]
            projects = [{"id": f"p{i+1:02d}", "title": f"Mock project {i+1}",
                         "type": "build" if i == 0 else "scenario", "origin": "course" if i == 0 else "invented",
                         "lectures": g, "goal": "Build the mock thing.", "concepts": ["webhook trigger"],
                         "prereqs": [f"p{i:02d}"] if i else [], "estimate_minutes": 60}
                        for i, g in enumerate(groups) if g]
            learner = re.search(r"<learner>\n(.*?)\n</learner>", prompt, re.S)
            cap = {"title": "Mock capstone", "type": "analysis", "goal": "All together.",
                   "concepts": [], "estimate_minutes": 180,
                   "learner_seen": bool(learner and "Fabric" in learner.group(1))}
            return json.dumps({"projects": projects, "capstone": cap, "skipped_known": []})
        if task == "modules":
            ids = re.findall(r"^- (m\d{2}) ", prompt, re.M)
            mods = [{"id": m, "title": f"Mock module {i + 1}", "mode": "code_build" if i == 0 else "tool_build",
                     "mini_build": "Build one small piece in n8n.", "concepts": ["webhook trigger"],
                     "size": "large" if i == 0 else "medium", "setup_minutes": 10 if i == 0 else 0}
                    for i, m in enumerate(ids)]
            return json.dumps({"overview": "You build a mock workflow, one piece in each module.",
                               "tools": [{"name": "n8n", "used_for": "workflows", "cost": "free",
                                          "free_path": "self-hosted n8n", "window": "api"},
                                         {"name": "OpenAI API", "used_for": "the model", "cost": "paid",
                                          "free_path": "a local model with Ollama", "window": "folder"}],
                               "modules": mods, "own_capstone": {"title": "Mock own capstone", "goal": "All of it."},
                               "setup": [{"name": "self-hosted n8n", "why": "the free path for n8n"}],
                               "arcs": [{"id": a, "title": f"Mock milestone {a}"}
                                        for a in sorted(set(re.findall(r", (a\d+)\]", prompt)))]})
        if task == "lesson":
            lid = (re.findall(r'<lecture id="(L\d+)"', prompt) or ["L001"])[0]
            return ("<lesson>\n## The idea in 3 lines\n\n1. A trigger starts a workflow.\n2. It saves manual work.\n"
                    "3. It listens, then it runs the next node.\n\n## What a trigger does\n\nA trigger node starts a "
                    "workflow. Use `Chat Trigger` for a first test, with **one** message.\n\n```\nn8n start\n```\n\n"
                    f"[[{lid}@00:30]]\n\n## Check yourself\n\n**Q:** What happens with no trigger?\n"
                    "**A:** Nothing starts the workflow.\n\n**Q:** Why test with one message?\n**A:** One input is "
                    "easy to check.\n</lesson>")
        if task == "spec":
            if "Type: capstone" in prompt and "Result kind:" not in prompt:
                raise LLMError("capstone prompt is missing its result kind")
            checks = [{"id": "c1", "what": "Workflow runs on test input", "how": "run", "detail": "Run it."}]
            return ("<spec>\n# Mock project\n\n## Goal\nBuild it.\n\n## Done when\n1. It runs.\n</spec>\n"
                    "<reading>\n# Reading\nMock chapter.\n</reading>\n"
                    "<solution>\n# Solution\nH1/H2/H3 ladder.\n</solution>\n"
                    f"<checks>\n{json.dumps(checks)}\n</checks>")
        return "{}"


def make_backend(cfg: dict, root=None, job: str = "prepare") -> Backend:
    name = os.environ.get("DEEPEND_BACKEND") or cfg["backend"]
    cfg = dict(cfg, backend=name, _root=root, _job=job)
    if os.environ.get("DEEPEND_MAX_CALLS"):
        cfg["max_calls_per_run"] = int(os.environ["DEEPEND_MAX_CALLS"])
    return {"claude-cli": ClaudeCLI, "api": AnthropicAPI, "mock": Mock}[name](cfg)


def extract_tag(text: str, tag: str) -> str | None:
    m = re.search(rf"<{tag}>\s*\n?(.*?)\n?\s*</{tag}>", text, re.S)
    return m.group(1).strip() if m else None


def extract_json(text: str):
    """Find the first JSON object or array in text."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.S)
    if fence:
        text = fence.group(1)
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError("No valid JSON in model output: " + text[:500])
