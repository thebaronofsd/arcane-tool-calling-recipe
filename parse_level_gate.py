#!/usr/bin/env python3
"""Pre-deploy parse-level gate: run the NEW repo parser over every emission
recorded in battery_before.jsonl + probe_live_20261210.jsonl.

Expectations:
- old 'leak' rows: new parser must produce tool_calls and zero markup residue.
- clean_parsed / no_call_prose rows: no markup present -> parse must be a no-op.
"""
import importlib.util, json, os, sys, tempfile

os.environ["QWEN4_LEAK_JOURNAL"] = os.path.join(tempfile.gettempdir(), "gate_journal.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("us", os.path.join(HERE, "universal_server.py"))
us = importlib.util.module_from_spec(spec)
sys.modules["us"] = us
spec.loader.exec_module(us)
parse = us.parse_qwen4_tool_calls
MARK = us._QWEN4_LEAK_MARK_RE

DIR = os.path.join(HERE, "results", "third-dialect-20261210")
rows = []
for fn in ("battery_before.jsonl", "battery_after.jsonl", "probe_live_after_20261210.jsonl"):
    p = os.path.join(DIR, fn)
    for line in open(p):
        r = json.loads(line)
        if r.get("event") == "call" or "content" in r:
            rows.append((fn, r))

fails = []
stats = {"leak_fixed": 0, "noop_clean": 0, "leak_still": 0, "unexpected": 0}
for fn, r in rows:
    content = r.get("content") or ""
    old_cls = r.get("classification") or r.get("probe") or "?"
    clean, calls = parse(content)
    residue = bool(MARK.search(clean))
    if MARK.search(content):
        if calls and not residue:
            stats["leak_fixed"] += 1
        else:
            stats["leak_still"] += 1
            fails.append((fn, old_cls, "unfixed-leak", bool(calls), residue, content[:120]))
    else:
        if calls is None and clean == content:
            stats["noop_clean"] += 1
        else:
            stats["unexpected"] += 1
            fails.append((fn, old_cls, "noop-violation", repr(clean)[:100]))

print("rows:", len(rows), stats)
for f in fails:
    print("FAIL:", f)
sys.exit(1 if fails else 0)
