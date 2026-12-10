#!/usr/bin/env python3
"""Adversarial battery for the THIRD tool-call dialect (name-tag form) on arcane :8003.

Matrix: {single-tool, hermes-12-tool schemas} x {with/without 'Do not answer in prose'}
        x {short, >50-msg long contexts} x 8 task seeds x {temp 0.0, 0.3}
        = 128 non-stream calls, plus a 24-call streaming pass. Pure stdlib.

Every response recorded verbatim to JSONL. Classifications:
  clean_parsed  - tool_calls present, no markup residue in content
  partial_leak  - tool_calls present BUT markup residue in content
  leak          - no tool_calls, markup present in content  (the bug)
  no_call_prose - no tool_calls, no markup (model behavior, not parser-attributable)
  error         - HTTP/parse failure

Usage: python3 battery_third_dialect.py   (env: BATTERY_URL, BATTERY_OUT, BATTERY_TAG)
"""
import json, os, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone

URL = os.environ.get("BATTERY_URL", "http://127.0.0.1:8003/v1/chat/completions")
OUT = os.environ.get("BATTERY_OUT", os.path.expanduser("~/arcane-tools/battery_third_dialect.jsonl"))
TAG = os.environ.get("BATTERY_TAG", "before")
MODEL = "qwen4-35b-a3b"
HDRS = {"Content-Type": "application/json", "Authorization": "***"}

# ---- leak detection (patterns assembled from fragments; transport eats literals) ----
_T = "tool_call"
LEAK_PATTERNS = [
    ("marker_open",  re.compile(r"<\|?" + _T)),
    ("marker_close", re.compile(r"<\|?/" + _T)),
    ("function_eq",  re.compile(r"<function\s*=")),
    ("parameter_eq", re.compile(r"<parameter\s*=")),
    ("fn_close",     re.compile(r"</function\s*>")),
    ("param_close",  re.compile(r"</parameter\s*>")),
    ("nametag_after_marker", re.compile(r"<\|?" + _T + r"\|?>\s*[A-Za-z_][\w]*\s*>")),
]

# ---- schemas ----
TERMINAL = {"type": "function", "function": {
    "name": "terminal", "description": "Execute a shell command and return stdout/stderr.",
    "parameters": {"type": "object", "properties": {
        "command": {"type": "string", "description": "Shell command to run."},
        "timeout": {"type": "integer", "description": "Timeout in seconds."}},
        "required": ["command"]}}}

def _fn(name, desc, params):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": params, "required": list(params)}}}

HERMES12 = [
    TERMINAL,
    _fn("read_file", "Read a text file with pagination.", {"path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}),
    _fn("write_file", "Write content to a file, replacing existing content.", {"path": {"type": "string"}, "content": {"type": "string"}}),
    _fn("patch", "Targeted find-and-replace edits in a file.", {"path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}),
    _fn("search_files", "Search file contents or find files by name.", {"pattern": {"type": "string"}, "path": {"type": "string"}}),
    _fn("execute_code", "Run Python that calls tools programmatically.", {"code": {"type": "string"}}),
    _fn("process_manage", "Poll, wait on, send input to, or kill background processes.", {"session_id": {"type": "string"}, "action": {"type": "string"}}),
    _fn("cronjob_manage", "Schedule recurring or one-off agent tasks.", {"action": {"type": "string"}, "schedule": {"type": "string"}}),
    _fn("todo_list", "Track a task list for multi-step work.", {"todos": {"type": "array"}}),
    _fn("clarify", "Ask the user one or more questions.", {"questions": {"type": "array"}}),
    _fn("web_search", "Search the web.", {"query": {"type": "string"}}),
    _fn("skill_view", "Load a skill's instructions.", {"name": {"type": "string"}}),
]
assert len(HERMES12) == 12

TASKS = [
    "Run `ls -la /tmp` with the terminal tool.",
    "Check disk free space on / with a terminal command.",
    "Read the first 5 lines of /etc/hosts using the terminal tool.",
    "List all Python files in the home directory via terminal.",
    "Get the current date and time using the terminal tool.",
    "Count how many lines are in /etc/passwd using terminal.",
    "Show the last 10 lines of /var/log/syslog via a terminal command.",
    "Check which process is listening on port 8003, using the terminal tool.",
]
PROSE_NONE = ""
PROSE_NOPROSE = "\n\nDo not answer in prose. Emit only the tool call."

# ---- long context: >50 messages of plausible agent history ----
_HIST_PAIRS = [
    ("cd ~/proj && ls", "main.py  tests/  pyproject.toml  build.log"),
    ("tail -5 build.log", "PASS test_parse_dialect\nPASS test_render_tools\nPASS test_splitter\n3 passed in 0.42s"),
    ("grep -rn 'def parse' src/", "src/parser.py:41:def parse_qwen4_tool_calls(text):"),
    ("head -20 src/parser.py", "import re\n\nMARK = '<tool_call>'\n\ndef parse(text):\n    ..."),
    ("git log --oneline -3", "a1b2c3d fix splitter boundary\n9e8d7c6 dual dialect parse\n5b4a3f2 initial recipe patch"),
    ("wc -l src/parser.py", "312 src/parser.py"),
    ("python3 -m pytest tests/ -q", ".................  [100%]\n17 passed in 1.2s"),
    ("cat pyproject.toml | head -8", "[project]\nname = 'arcane-tools'\nversion = '0.1.0'"),
]
def long_history():
    msgs = []
    for i in range(26):
        cmd, out = _HIST_PAIRS[i % len(_HIST_PAIRS)]
        msgs.append({"role": "user", "content": "Continue the inspection step %d." % (i + 1)})
        msgs.append({"role": "assistant", "content": None, "tool_calls": [
            {"id": "call_%d" % (i + 1), "type": "function",
             "function": {"name": "terminal", "arguments": json.dumps({"command": cmd})}}]})
        msgs.append({"role": "tool", "tool_call_id": "call_%d" % (i + 1), "content": out})
    return msgs  # 78 messages

LONG_MSGS = long_history()
assert len(LONG_MSGS) > 50

def build_messages(task, prose, ctx):
    if ctx == "short":
        return [{"role": "user", "content": task + prose}]
    return LONG_MSGS + [{"role": "user", "content": task + prose}]

def classify(content, tool_calls):
    hits = [name for name, p in LEAK_PATTERNS if content and p.search(content)]
    if tool_calls and not hits:
        return "clean_parsed", hits
    if tool_calls and hits:
        return "partial_leak", hits
    if hits:
        return "leak", hits
    return "no_call_prose", hits

def call_nonstream(payload):
    t0 = time.time()
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers=HDRS)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            j = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"status": e.code, "error": e.read().decode()[:300], "latency": time.time() - t0}
    except Exception as e:
        return {"status": -1, "error": repr(e)[:300], "latency": time.time() - t0}
    ch = j["choices"][0]
    msg = ch.get("message") or {}
    return {"status": 200, "latency": time.time() - t0,
            "finish_reason": ch.get("finish_reason"),
            "content": msg.get("content") or "",
            "reasoning_content": msg.get("reasoning_content"),
            "tool_calls": msg.get("tool_calls")}

def call_stream(payload):
    t0 = time.time()
    payload = dict(payload); payload["stream"] = True
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers=HDRS)
    content, tcs, finish = "", [], None
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    j = json.loads(data)
                except ValueError:
                    continue
                chs = j.get("choices") or []
                if not chs:
                    continue
                dl = chs[0].get("delta") or {}
                if dl.get("content"):
                    content += dl["content"]
                if dl.get("tool_calls"):
                    for tc in dl["tool_calls"]:
                        fn = tc.get("function") or {}
                        for slot in tcs:
                            if slot.get("index") == tc.get("index"):
                                slot["function"]["arguments"] = slot["function"].get("arguments", "") + (fn.get("arguments") or "")
                                break
                        else:
                            tcs.append({"index": tc.get("index"), "id": tc.get("id"),
                                        "function": {"name": fn.get("name") or "", "arguments": fn.get("arguments") or ""}})
                if chs[0].get("finish_reason"):
                    finish = chs[0]["finish_reason"]
    except urllib.error.HTTPError as e:
        return {"status": e.code, "error": e.read().decode()[:300], "latency": time.time() - t0}
    except Exception as e:
        return {"status": -1, "error": repr(e)[:300], "latency": time.time() - t0}
    return {"status": 200, "latency": time.time() - t0, "finish_reason": finish,
            "content": content, "tool_calls": tcs or None}

def record(fh, row):
    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    fh.flush()

def main():
    n = 0
    counts = {}
    with open(OUT, "w") as fh:
        record(fh, {"event": "meta", "tag": TAG, "ts": datetime.now(timezone.utc).isoformat(),
                    "url": URL, "matrix": "2 schemas x 2 prose x 2 ctx x 8 tasks x 2 temps + 24 stream"})
        # ---- non-stream matrix ----
        for sname, schema in (("single", [TERMINAL]), ("hermes12", HERMES12)):
            for pname, prose in (("prose", PROSE_NONE), ("noprose", PROSE_NOPROSE)):
                for ctx in ("short", "long"):
                    for ti, task in enumerate(TASKS):
                        for temp in (0.0, 0.3):
                            payload = {"model": MODEL, "temperature": temp, "seed": 1234 + ti,
                                       "max_tokens": 500, "tools": schema,
                                       "messages": build_messages(task, prose, ctx)}
                            res = call_nonstream(payload)
                            row = {"event": "call", "tag": TAG, "phase": "nonstream",
                                   "schema": sname, "prose": pname, "ctx": ctx,
                                   "ctx_msgs": 1 if ctx == "short" else len(LONG_MSGS) + 1,
                                   "task": ti, "temp": temp, "seed": 1234 + ti,
                                   "ts": datetime.now(timezone.utc).isoformat()}
                            if res.get("status") != 200:
                                row.update(classification="error", error=res.get("error"),
                                           status=res.get("status"), latency=round(res["latency"], 2))
                            else:
                                cls, hits = classify(res.get("content") or "", res.get("tool_calls"))
                                row.update(classification=cls, leak_hits=hits,
                                           status=200, latency=round(res["latency"], 2),
                                           finish_reason=res.get("finish_reason"),
                                           tool_calls=res.get("tool_calls"),
                                           content=res.get("content"),
                                           reasoning_excerpt=(res.get("reasoning_content") or "")[:200] or None)
                            counts[row["classification"]] = counts.get(row["classification"], 0) + 1
                            n += 1
                            record(fh, row)
                            print("[%03d] %s/%s/%s t%s -> %s (%.1fs)" % (
                                n, sname, pname, ctx, temp, row["classification"], row.get("latency", 0)), flush=True)
        # ---- streaming pass: 3 representative cells x 8 tasks ----
        stream_cells = [("single", "noprose", "short"), ("hermes12", "noprose", "short"), ("hermes12", "prose", "long")]
        for sname, pname, ctx in stream_cells:
            schema = [TERMINAL] if sname == "single" else HERMES12
            prose = PROSE_NOPROSE if pname == "noprose" else PROSE_NONE
            for ti, task in enumerate(TASKS):
                payload = {"model": MODEL, "temperature": 0.0, "max_tokens": 500,
                           "tools": schema, "messages": build_messages(task, prose, ctx)}
                res = call_stream(payload)
                row = {"event": "call", "tag": TAG, "phase": "stream",
                       "schema": sname, "prose": pname, "ctx": ctx,
                       "ctx_msgs": 1 if ctx == "short" else len(LONG_MSGS) + 1,
                       "task": ti, "temp": 0.0, "ts": datetime.now(timezone.utc).isoformat()}
                if res.get("status") != 200:
                    row.update(classification="error", error=res.get("error"), status=res.get("status"))
                else:
                    cls, hits = classify(res.get("content") or "", res.get("tool_calls"))
                    row.update(classification=cls, leak_hits=hits, status=200,
                               latency=round(res["latency"], 2), finish_reason=res.get("finish_reason"),
                               tool_calls=res.get("tool_calls"), content=res.get("content"))
                counts[row["classification"]] = counts.get(row["classification"], 0) + 1
                n += 1
                record(fh, row)
                print("[%03d] stream %s/%s/%s -> %s" % (n, sname, pname, ctx, row["classification"]), flush=True)
        # ---- summary ----
        parser_leaks = counts.get("leak", 0) + counts.get("partial_leak", 0)
        summary = {"tag": TAG, "total_calls": n, "counts": counts,
                   "parser_attributable_leaks": parser_leaks,
                   "done_ts": datetime.now(timezone.utc).isoformat()}
        record(fh, {"event": "summary", **summary})
        print("\n=== SUMMARY (%s) ===" % TAG)
        print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()