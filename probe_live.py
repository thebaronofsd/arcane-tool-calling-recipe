#!/usr/bin/env python3
"""Fresh liveness probe: reproduce v1 battery leak cells against live :8003, today."""
import json, urllib.request, time

URL = "http://b70s:8003/v1/chat/completions"
HDRS = {"Content-Type": "application/json"}

TERMINAL = {"type": "function", "function": {
    "name": "terminal", "description": "Execute a shell command and return stdout/stderr.",
    "parameters": {"type": "object", "properties": {
        "command": {"type": "string", "description": "Shell command to run."},
        "timeout": {"type": "integer", "description": "Timeout in seconds."}},
        "required": ["command"]}}}

def fn(name, desc, params):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": params, "required": list(params)}}}

HERMES12 = [TERMINAL] + [
    fn("read_file", "Read a text file with pagination.", {"path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}),
    fn("write_file", "Write content to a file, replacing existing content.", {"path": {"type": "string"}, "content": {"type": "string"}}),
    fn("patch", "Targeted find-and-replace edits in a file.", {"path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}),
    fn("search_files", "Search file contents or find files by name.", {"pattern": {"type": "string"}, "path": {"type": "string"}}),
    fn("execute_code", "Run Python that calls tools programmatically.", {"code": {"type": "string"}}),
    fn("process_manage", "Poll, wait on, send input to, or kill background processes.", {"session_id": {"type": "string"}, "action": {"type": "string"}}),
    fn("cronjob_manage", "Schedule recurring or one-off agent tasks.", {"action": {"type": "string"}, "schedule": {"type": "string"}}),
    fn("todo_list", "Track a task list for multi-step work.", {"todos": {"type": "array"}}),
    fn("clarify", "Ask the user one or more questions.", {"questions": {"type": "array"}}),
    fn("web_search", "Search the web.", {"query": {"type": "string"}}),
    fn("skill_view", "Load a skill's instructions.", {"name": {"type": "string"}}),
]

# Cells that leaked in the v1 battery (single/prose/short task6; hermes12/prose/short task4)
PROBES = [
    ("single-prose-short-task6-t0", [TERMINAL], "Show the last 10 lines of /var/log/syslog via a terminal command.", 0.0, 1240),
    ("hermes12-prose-short-task4-t0", HERMES12, "Get the current date and time using the terminal tool.", 0.0, 1238),
    ("single-prose-short-task6-t03", [TERMINAL], "Show the last 10 lines of /var/log/syslog via a terminal command.", 0.3, 1240),
    ("control-noprose-task6-t0", [TERMINAL], "Show the last 10 lines of /var/log/syslog via a terminal command.\n\nDo not answer in prose. Emit only the tool call.", 0.0, 1240),
]

out = []
for name, schema, prompt, temp, seed in PROBES:
    payload = {"model": "qwen4-35b-a3b", "temperature": temp, "seed": seed,
               "max_tokens": 500, "tools": schema,
               "messages": [{"role": "user", "content": prompt}]}
    t0 = time.time()
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers=HDRS)
    with urllib.request.urlopen(req, timeout=300) as r:
        j = json.loads(r.read())
    ch = j["choices"][0]
    msg = ch.get("message") or {}
    content = msg.get("content") or ""
    tc = msg.get("tool_calls")
    leaked = ("<tool_call" in content) or ("<function=" in content) or ("<parameter" in content)
    row = {"probe": name, "status": 200, "latency": round(time.time() - t0, 2),
           "finish_reason": ch.get("finish_reason"), "has_tool_calls": bool(tc),
           "markup_in_content": leaked, "content": content,
           "tool_calls": tc}
    out.append(row)
    print(json.dumps({k: v for k, v in row.items() if k != "content"}, ensure_ascii=False))
    print("CONTENT:", repr(content)[:400])
    print()

with open("/home/thebaronofsd/arcane-tool-calling-recipe/results/third-dialect-20261210/probe_live_20261210.jsonl", "w") as fh:
    for row in out:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
print("saved probe_live_20261210.jsonl")
