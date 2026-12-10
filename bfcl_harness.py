"""BFCL v1 non-live harness against the Arcane universal_server on :8003.

Scoring: function-name set match + per-call arguments JSON-dict equality
(approximation of BFCL's official Python-AST match; labeled as such).
Ground truth = tool_calls on the trailing assistant message of each row.
Run on b70s: python3 bfcl_harness.py [path-to-rows.json] [workers]
"""
import json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

URL = "http://127.0.0.1:8003/v1/chat/completions"
H = {"Content-Type": "application/json"}
ROWS_PATH = sys.argv[1] if len(sys.argv) > 1 else "/home/thebaronofsd/arcane-tools/bfcl_rows_all.json"
WORKERS = int(sys.argv[2]) if len(sys.argv) > 2 else 6
MAX_TOKENS = 512


def norm_args(s):
    try:
        return json.loads(s) if isinstance(s, str) else s
    except ValueError:
        return None


def score_row(row):
    messages = row["messages"]
    tools = json.loads(row["tools"]) if isinstance(row["tools"], str) else row["tools"]
    # ground truth: trailing assistant tool_calls
    gt = None
    inp = list(messages)
    if inp and inp[-1].get("role") == "assistant" and inp[-1].get("tool_calls"):
        gt = inp[-1]["tool_calls"]
        inp = inp[:-1]
    payload = {"model": "qwen4-35b-a3b", "temperature": 0, "max_tokens": MAX_TOKENS,
               "messages": inp, "tools": tools}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers=H)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            j = json.loads(r.read())
    except Exception as e:
        return {"id": row["extra"]["id"], "error": f"request: {e}", "latency": time.time() - t0}
    lat = time.time() - t0
    ch = j["choices"][0]
    pred = ch["message"].get("tool_calls") or []
    content = ch["message"].get("content") or ""
    if gt is None:
        return {"id": row["extra"]["id"], "error": "no ground truth", "latency": lat}
    gt_names = sorted(c["function"]["name"] for c in gt)
    pred_names = sorted(c["function"]["name"] for c in pred)
    name_ok = gt_names == pred_names
    args_ok = False
    if name_ok:
        # Multiset matching: each gt call consumes one distinct pred call with
        # the same name and normalized-equal args (handles duplicate names).
        remaining = list(pred)
        args_ok = True
        for g in gt:
            gname, gargs = g["function"]["name"], norm_args(g["function"]["arguments"])
            found = False
            for i, p in enumerate(remaining):
                if p["function"]["name"] == gname and norm_args(p["function"]["arguments"]) == gargs:
                    remaining.pop(i)
                    found = True
                    break
            if not found:
                args_ok = False
                break
    return {"id": row["extra"]["id"], "name_ok": name_ok, "args_ok": args_ok,
            "finish": ch["finish_reason"], "latency": lat,
            "gt": gt_names, "pred": pred_names,
            "gt_args": [norm_args(c["function"]["arguments"]) for c in gt],
            "pred_args": [norm_args(c["function"]["arguments"]) for c in pred],
            "content_head": content[:120], "error": None}


def main():
    data = json.load(open(ROWS_PATH))
    results = {}
    for cfg, rows in data.items():
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = {ex.submit(score_row, r): r["extra"]["id"] for r in rows}
            done = 0
            for f in as_completed(futs):
                res = f.result()
                results[res["id"]] = res
                done += 1
                if done % 50 == 0:
                    print(f"[{cfg}] {done}/{len(rows)} ({time.time()-t0:.0f}s)", flush=True)
        rs = [r for r in results.values() if r["id"].startswith(cfg + "_")]
        n = len(rs)
        errs = sum(1 for r in rs if r.get("error"))
        nm = sum(1 for r in rs if r.get("name_ok"))
        am = sum(1 for r in rs if r.get("args_ok"))
        both = sum(1 for r in rs if r.get("name_ok") and r.get("args_ok"))
        lats = sorted(r["latency"] for r in rs if not r.get("error"))
        med = lats[len(lats) // 2] if lats else 0
        print(f"== {cfg}: n={n} errors={errs} name_acc={nm/n:.1%} args_acc={am/n:.1%} "
              f"both_acc={both/n:.1%} med_latency={med:.1f}s", flush=True)
    with open("/home/thebaronofsd/arcane-tools/bfcl_results.json", "w") as f:
        json.dump(results, f, indent=1)
    print("WROTE /home/thebaronofsd/arcane-tools/bfcl_results.json")


if __name__ == "__main__":
    main()