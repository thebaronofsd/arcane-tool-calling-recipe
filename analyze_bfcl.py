"""Classify BFCL failure modes from saved results."""
import json
import re
from collections import Counter

RUN1 = json.load(open("/home/thebaronofsd/arcane-tools/bfcl_results_run1.json"))

TOOLISH = re.compile(r"<\s*(tool_call|function_calls|invoke|function=)|\{\s*\"name\"\s*:", re.I)

def classify(r):
    if r.get("error"):
        return "error"
    pred = r.get("pred") or []
    gt = r.get("gt") or []
    finish = r.get("finish")
    content = r.get("content_head") or ""
    if not r.get("name_ok"):
        if not pred and TOOLISH.search(content):
            return "format_leak"
        if not pred:
            return "no_call"
        return "wrong_function"
    # names ok
    if not r.get("args_ok"):
        return "args_mismatch"
    return "pass"

for cfg in ("simple", "multiple", "parallel", "parallel_multiple"):
    pat = re.compile(r"^" + cfg + r"_\d+$")
    rows = [r for r in RUN1.values() if pat.match(r["id"])]
    c = Counter(classify(r) for r in rows)
    n = len(rows)
    print(f"== {cfg} (n={n}):")
    for k, v in c.most_common():
        print(f"   {k:16s} {v:4d}  ({v/n:.1%})")

# Sample args_mismatch cases: show gt vs pred args.
print("\n--- args_mismatch samples (simple) ---")
shown = 0
for r in RUN1.values():
    if r["id"].startswith("simple_") and classify(r) == "args_mismatch" and shown < 5:
        print(r["id"], "| gt:", r.get("gt_args"), "| pred:", r.get("pred_args"))
        shown += 1

print("\n--- format_leak samples (any) ---")
shown = 0
for r in RUN1.values():
    if classify(r) == "format_leak" and shown < 3:
        print(r["id"], "| finish:", r.get("finish"), "| content:", (r.get("content_head") or "")[:100])
        shown += 1

print("\n--- no_call samples (any) ---")
shown = 0
for r in RUN1.values():
    if classify(r) == "no_call" and shown < 3:
        print(r["id"], "| finish:", r.get("finish"), "| content:", (r.get("content_head") or "")[:100])
        shown += 1