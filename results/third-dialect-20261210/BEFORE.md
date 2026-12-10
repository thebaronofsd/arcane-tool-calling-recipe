# BEFORE corpus — third dialect leak (2026-12-10)

## Provenance
- Live b70s :8003, universal_server_tools.py PID 2274905 (started Dec 09; no restart
  since corpus ran). Deployed wrapper md5 f3313d0fec80a4d9e644a204bb408a9d == repo
  universal_server.py md5 (2026-12-10). Deployed == recipe code.
- battery_before.jsonl: 152 calls (128 non-stream + 24 stream), 2026-12-10
  14:42-14:45 UTC, b70s vs 127.0.0.1:8003, verbatim. Client: battery_third_dialect.py.
- Matrix: {single, hermes-12} x {prose, noprose} x {short, 79-msg long} x 8 seeds
  x {t0.0, t0.3} + 24 stream.
- Liveness: probe_live_20261210.jsonl — 3/3 leak cells reproduced byte-identical
  2026-12-10 from dev host; noprose control clean.

## Before-numbers
clean_parsed 119 | leak 6 | no_call_prose 27 | partial_leak 0 | error 0 | TOTAL 152
- Parser-attributable leaks: 6/152 = 3.9%; non-stream 6/128 = 4.7%; stream 0/24.
- Leak cells (all WITHOUT "Do not answer in prose"): single/prose/short task6 x2,
  single/prose/long task7 x2, hermes12/prose/short task4 x2.
- noprose: 0 leaks / 80 calls. SPEC's prose-trigger correlation did NOT reproduce.
- no_call_prose (27): model behavior, not parser-attributable.
- temp 0.0 vs 0.3 identical per cell/seed.

## Leak shapes (rows in leaks_verbatim.json)
1. Closed, name-tag + parameter= hybrid (x2):
   "" — body lacks <function=, not JSON -> parser None -> leak.
2. Unclosed marker, function= body (x2): never matches -> leak.
3. Unclosed marker, bare name-tag, empty body (x2): " -> leak.