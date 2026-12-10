#!/usr/bin/env python3
"""Extract leak rows + counts from battery_before.jsonl into leaks_verbatim.json."""
import json

src = "results/third-dialect-20261210/battery_before.jsonl"
leaks = []
counts = {}
for line in open(src):
    r = json.loads(line)
    if r.get("event") == "call":
        counts[r["classification"]] = counts.get(r["classification"], 0) + 1
        if r["classification"] in ("leak", "partial_leak"):
            leaks.append(r)
with open("results/third-dialect-20261210/leaks_verbatim.json", "w") as fh:
    json.dump(leaks, fh, indent=2, ensure_ascii=False)
print("counts:", counts)
print("leak rows saved:", len(leaks))
