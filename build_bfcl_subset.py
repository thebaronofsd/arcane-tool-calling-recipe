#!/usr/bin/env python3
"""Build BFCL subset rows (first 50 per category) + baseline metrics from the
prior full-run results, for the post-deploy regression comparison."""
import json

rows = json.load(open("/home/thebaronofsd/arcane-tools/bfcl_rows_parallel.json"))
prior = json.load(open("/home/thebaronofsd/arcane-tools/bfcl_results.json"))

subset = {}
ids = []
for cfg, lst in rows.items():
    subset[cfg] = lst[:50]
    ids += [r["extra"]["id"] for r in lst[:50]]

out = "/home/thebaronofsd/arcane-tools/third-dialect-20261210/bfcl_subset_rows.json"
import os
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(subset, open(out, "w"))

base = {i: prior[i] for i in ids if i in prior}
n = len(base)
nok = sum(1 for v in base.values() if v.get("name_ok"))
aok = sum(1 for v in base.values() if v.get("name_ok") and v.get("args_ok"))
err = sum(1 for v in base.values() if v.get("error"))
summary = {"n": n, "name_ok": nok, "name_acc": round(nok / n, 4),
           "args_ok": aok, "args_acc": round(aok / n, 4), "errors": err}
json.dump(summary, open("/home/thebaronofsd/arcane-tools/third-dialect-20261210/bfcl_subset_baseline.json", "w"), indent=1)
print("subset rows:", out, "| baseline:", summary)
