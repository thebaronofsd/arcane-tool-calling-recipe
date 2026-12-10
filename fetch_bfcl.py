"""Fetch BFCL v1 non-live rows (all configs) from HF datasets-server into local JSON."""
import json, time, urllib.request

DS = "minpeter/bfcl-v1-non-live-ast-parsed"
CONFIGS = ["simple", "multiple", "parallel", "parallel_multiple"]
BASE = f"https://datasets-server.huggingface.co/rows?dataset={DS}&split=train"

out = {}
for cfg in CONFIGS:
    rows, offset, length = [], 0, 100
    while offset < 3000:
        url = f"{BASE}&config={cfg}&offset={offset}&length={length}"
        for attempt in range(5):
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    d = json.loads(r.read())
                break
            except Exception as e:
                if attempt == 4:
                    raise
                time.sleep(3 * (attempt + 1))
        if "rows" not in d:
            print(cfg, "API error at offset", offset, json.dumps(d)[:150])
            break
        rows.extend(x["row"] for x in d["rows"])
        if len(d["rows"]) < length:
            break
        offset += length
    out[cfg] = rows
    print(cfg, len(rows), "rows")

with open("/tmp/bfcl_rows_all.json", "w") as f:
    json.dump(out, f)
print("WROTE /tmp/bfcl_rows_all.json")