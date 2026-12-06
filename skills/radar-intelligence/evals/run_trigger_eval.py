#!/usr/bin/env python3
"""Skill trigger evaluation with real Claude Code runs (cross-platform).

Same idea as skill-creator's run_eval.py, rewritten so it also runs on Windows (no select() on pipes) and so it
tests the real thing: the skill is installed into a temporary project's .claude/skills/, then every query in
trigger_evals.json is sent to `claude -p` and the stream is watched for the model loading radar-intelligence
(the Skill tool, or a Read of its SKILL.md) within its first few tool calls.

    python evals/run_trigger_eval.py                         # all queries, 1 run each
    python evals/run_trigger_eval.py --runs 3 --workers 4 --model claude-opus-5-5
    python evals/run_trigger_eval.py --out evals/results/trigger-2026-12-06.json

Needs the Claude Code CLI and credentials; each query is a real (billed) model call. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
NAME = "radar-intelligence"


def find_claude(explicit: str | None) -> list[str]:
    if explicit:
        return [explicit]
    found = shutil.which("claude")
    if not found:
        raise SystemExit("找不到 claude CLI。請安裝 Claude Code 或以 --claude 指定路徑。")
    if os.name == "nt" and found.lower().endswith((".cmd", ".bat")):
        # Avoid cmd.exe argument parsing (quotes, &, non-ASCII) by calling the native binary behind the npm shim.
        native = Path(found).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if native.exists():
            return [str(native)]
    return [found]


def make_project() -> Path:
    root = Path(tempfile.mkdtemp(prefix="radar-trigger-"))
    dest = root / ".claude" / "skills" / NAME
    dest.mkdir(parents=True)
    for item in ("SKILL.md", "references", "scripts", "examples"):
        src = SKILL / item
        if src.is_dir():
            shutil.copytree(src, dest / item, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, dest / item)
    return root


def loads_skill(tool: str, raw_input: str) -> bool:
    """The Skill tool naming this skill, or a Read of its SKILL.md (not of other files in its folder)."""
    try:
        data = json.loads(raw_input or "{}")
    except ValueError:
        data = {}
    if tool == "Skill":
        return NAME in str(data.get("skill", raw_input))
    if tool == "Read":
        path = str(data.get("file_path", raw_input)).replace("\\", "/")
        return path.endswith(f"{NAME}/SKILL.md")
    return False


def run_query(claude: list[str], query: str, project: Path, timeout: float, model: str | None,
              max_tool_calls: int) -> dict:
    cmd = [*claude, "-p", query, "--output-format", "stream-json", "--verbose", "--include-partial-messages"]
    if model:
        cmd += ["--model", model]
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}  # allow nesting inside a Claude Code session
    process = subprocess.Popen(cmd, cwd=project, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
    lines: queue.Queue[bytes | None] = queue.Queue()

    def pump() -> None:
        for raw in process.stdout:  # type: ignore[union-attr]
            lines.put(raw)
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    started = time.time()
    tools: list[str] = []
    matched: str | None = None
    message_had_tool = False
    current: dict | None = None
    verdict: bool | None = None
    error: str | None = None
    try:
        while verdict is None and time.time() - started < timeout:
            try:
                raw = lines.get(timeout=1)
            except queue.Empty:
                continue
            if raw is None:
                break
            try:
                event = json.loads(raw.decode("utf-8", errors="replace"))
            except ValueError:
                continue
            if event.get("type") == "stream_event":
                inner = event.get("event", {})
                kind = inner.get("type")
                if kind == "message_start":
                    message_had_tool = False
                elif kind == "content_block_start" and inner.get("content_block", {}).get("type") == "tool_use":
                    current = {"name": inner["content_block"].get("name", ""), "input": ""}
                    message_had_tool = True
                elif kind == "content_block_delta" and current is not None:
                    current["input"] += inner.get("delta", {}).get("partial_json", "")
                elif kind == "content_block_stop" and current is not None:
                    tools.append(current["name"])
                    if loads_skill(current["name"], current["input"]):
                        verdict, matched = True, f"{current['name']} {current['input'][:160]}"
                    elif len(tools) >= max_tool_calls:
                        verdict = False
                    current = None
                elif kind == "message_stop" and not message_had_tool and not tools:
                    verdict = False  # the first reply finished without any tool call: the skill was not loaded
            elif event.get("type") == "result":
                # A failed run (rate limit, auth, API error) says nothing about triggering: record it as an error
                # instead of counting it as "did not trigger".
                if event.get("is_error") or str(event.get("subtype", "")).startswith("error"):
                    error = str(event.get("result") or event.get("subtype"))[:200]
                else:
                    verdict = False
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
    elapsed = time.time() - started
    if verdict is None and error is None:
        error = "timeout" if elapsed >= timeout else "no result event (CLI exited early)"
    return {"triggered": bool(verdict), "error": error, "tools": tools, "matched": matched, "seconds": round(elapsed, 1)}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--eval-set", default=str(SKILL / "evals" / "trigger_evals.json"))
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=420)
    parser.add_argument("--max-tool-calls", type=int, default=3, help="give up after this many other tool calls")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--model")
    parser.add_argument("--claude", help="path to the claude executable")
    parser.add_argument("--out", help="write the JSON report here")
    args = parser.parse_args()

    claude = find_claude(args.claude)
    evals = json.loads(Path(args.eval_set).read_text(encoding="utf-8"))
    project = make_project()
    jobs = [(i, item, r) for i, item in enumerate(evals) for r in range(args.runs)]
    results: dict[int, list[dict]] = {i: [] for i in range(len(evals))}
    print(f"{len(evals)} queries × {args.runs} runs, skill installed at {project / '.claude' / 'skills' / NAME}")
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(run_query, claude, item["query"], project, args.timeout, args.model,
                                   args.max_tool_calls): (i, item) for i, item, _ in jobs}
            for future, (i, item) in futures.items():
                outcome = future.result()
                results[i].append(outcome)
                mark = "ERROR  " if outcome["error"] else "TRIGGER" if outcome["triggered"] else "-------"
                print(f"[{mark}] expect={'yes' if item['should_trigger'] else 'no '} {outcome['seconds']:>6}s "
                      f"tools={outcome['tools']} {item['query'][:60]}" + (f"  [{outcome['error']}]" if outcome["error"] else ""))
    finally:
        shutil.rmtree(project, ignore_errors=True)

    rows = []
    for i, item in enumerate(evals):
        valid = [r for r in results[i] if not r["error"]]
        rate = sum(r["triggered"] for r in valid) / len(valid) if valid else None
        passed = None if rate is None else (rate >= args.threshold) == item["should_trigger"]
        rows.append({"query": item["query"], "should_trigger": item["should_trigger"], "trigger_rate": rate,
                     "valid_runs": len(valid), "pass": passed, "runs": results[i]})
    positives = [r for r in rows if r["should_trigger"]]
    negatives = [r for r in rows if not r["should_trigger"]]
    summary = {
        "skill": NAME, "model": args.model or "default", "runs_per_query": args.runs,
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "passed": sum(1 for r in rows if r["pass"]), "total": len(rows),
        "inconclusive": sum(1 for r in rows if r["pass"] is None),
        "errored_runs": sum(1 for r in rows for run in r["runs"] if run["error"]),
        "recall": sum(1 for r in positives if r["pass"]) / max(1, len(positives)),
        "specificity": sum(1 for r in negatives if r["pass"]) / max(1, len(negatives)),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps({"summary": summary, "results": rows}, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
