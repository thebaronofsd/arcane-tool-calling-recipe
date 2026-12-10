#!/usr/bin/env python3
"""Cross-check leak distribution across battery dimensions."""
import json

rows = [json.loads(l) for l in open("results/third-dialect-20261210/battery_before.jsonl")
        if '"event": "call"' in l]
by = {}
for r in rows:
    key = (r["phase"], r["schema"], r["prose"], r["ctx"])
    by.setdefault(key, {"n": 0, "leak": 0, "clean": 0, "prose_only": 0})
    by[key]["n"] += 1
    c = r["classification"]
    if c in ("leak", "partial_leak"):
        by[key]["leak"] += 1
    elif c == "clean_parsed":
        by[key]["clean"] += 1
    elif c == "no_call_prose":
        by[key]["prose_only"] += 1
for k in sorted(by):
    print(k, by[k])
tot = sum(v["n"] for v in by.values())
lk = sum(v["leak"] for v in by.values())
print("TOTAL", tot, "LEAKS", lk, "rate %.1f%%" % (100.0 * lk / tot))
ns = [r for r in rows if r["phase"] == "nonstream"]
print("nonstream leaks:", sum(1 for r in ns if r["classification"] in ("leak", "partial_leak")), "/", len(ns))
st = [r for r in rows if r["phase"] == "stream"]
print("stream leaks:", sum(1 for r in st if r["classification"] in ("leak", "partial_leak")), "/", len(st))
nop = [r for r in rows if r["prose"] == "noprose"]
print("noprose leaks:", sum(1 for r in nop if r["classification"] in ("leak", "partial_leak")), "/", len(nop))
