# Tool-Calling Recipe — Qwen4-35B-A3B GGUF on Arcane / `b70_engine`

A working, benchmarked recipe for serving **Qwen4-35B-A3B** (UD-Q4_K_XL GGUF) through the
Arcane universal `b70_engine` on a single B70 GPU, with **native tool calling that handles the
GGUF chat template's XML dialect, the model's JSON / pipe-delimited dialect, and the third
name-tag dialect (fixed 2026-12-10, RECIPE.md §8)** — plus the benchmark harnesses and raw
results used to validate it. Last updated: 2026-12-10.

---

## Results

| Benchmark | Result | Public anchor | Note |
|---|---|---|---|
| **BFCL v1** (non-live, AST-parsed) | simple 58.2% name / 37.2% args · multiple 54.0 / 34.0 · parallel 34.5 / 25.5 · parallel_multiple 38.0 / 22.5 | none published for this model | 1,000 rows, temp 0. Scorer is an **approximation** of BFCL's official AST match (name-set + per-call args JSON equality). |
| **Terminal-Bench** (`terminal-bench-core`, 80 tasks) | **33 / 80 = 41.25%** | model card cites **TB 4.1 = 21.2%** | ~2× the published rate. **Lower bound** — 32 of 47 unresolved tasks were `agent_timeout` under serialized `--slots 1` serving. |
| **Third-dialect parser leaks** (152-call adversarial battery, live endpoint) | **6 → 0** (3.9% → 0% parser-attributable) | n/a | 2026-12-10 fix; grammar + regexes in RECIPE.md §8, verbatim leaks in `results/third-dialect-20261210/`. |

> **No public Qwen4-35B-A3B BFCL entry exists.** The closest published anchor is
> `Qwen3-30B-A3B-Instruct-2507 (FC)` at 85.77% Non-Live AST — a different, larger-context
> instruct variant, so the gap is not strictly apples-to-apples. The Terminal-Bench anchor
> (21.2%) was pixel-verified against the model card's chart legend.

---

## Why this recipe exists

Two non-obvious problems had to be solved to get reliable tool calling out of this model on
this engine:

### 1. Two tool-call dialects, one shipped parser

The GGUF chat template (`gguf_chat_template.jinja`) renders tools and expects tool calls in a
**plain-angle XML dialect**:

```
<tool_call>
<function=get_weather>
<parameter=city>Paris
</function>
</tool_call>
```

But the model also emits a **pipe-delimited / JSON-style** dialect in the wild:

```
<|tool_call|>
{"name": "get_weather", "arguments": {"city": "Tokyo"}}
<|tool_call|>
```

The engine's shipped parser only understood the XML dialect, so JSON-dialect calls fell through
as raw text into the response. The patch makes the parser accept **both** (four open and four
close marker variants), gated so it only fires when `tools` are present.

The open variants are `<tool_call>`, `<|tool_call|>`, `<|tool_call>`, `<tool_call|>`;
the close variants are `</tool_call>`, `</|tool_call|>`, `</|tool_call>`, `</tool_call|>`;
plus the `</im_end>` turn terminator. The scrub regex covers all eight open/close forms:
`<|?/?tool_call|?>`.

### 2. Marker corruption during the fix

The model's special tokens are literal strings such as `<|tool_call|>`. Editing the parser's
marker constants through normal tool / transport channels **intermittently strips or rewrites
those literals**, silently writing duplicated or truncated markers into the source. The fix used
here: assemble every marker **programmatically** from fragments (`"tool_call"`, `"|"`, `chr()`
codes) so no complete literal ever has to survive transit intact, then **byte-verify** the
written file (`od -c` / length checks) rather than trusting the displayed text.
`fix_tokens.py` and `gen_dual_tests.py` in this repo demonstrate the pattern.

---

## What was changed

In `universal_server.py` (the patched Arcane universal server):

- **`_QWEN4_MARKERS` / `_QWEN4_CLOSERS`** — repaired to hold all four open and four close marker
  variants (plain + pipe-delimited), assembled from fragments, plus the `</im_end>` turn
  terminator.
- **`_QWEN4_MARKER_SCRUB_RE`** — a scrub regex covering the eight open/close variants, applied
  before `json.loads` in the JSON branch, so duplicated / leaked open markers (observed on terse
  prompts) don't break argument parsing.
- **Third dialect (2026-12-10)** — `_QWEN4_NAMETAG_RE` / `_QWEN4_BAREPARAM_RE` name-tag body
  parser, `_QWEN4_OPEN_RE` unclosed-marker capture, span-based content removal (parsed calls
  leave zero markup), and an OSError-safe leak journal (`$QWEN4_LEAK_JOURNAL`). Grammar,
  regexes, before/after rates: RECIPE.md §8; verbatim leaks: `results/third-dialect-20261210/`.
- **Injection guard** — the tools body is tokenized with `allow_special=False`, so injected schema
  text can never become a control token. The battery asserts this as a *security property*, not
  model temperament.
- **Gating** — the tool splitter only fires when `tools` are present and the engine arch is
  `qwen4exp`, so plain chat (no tools) is unaffected.

---

## Reproduce

```bash
# 1. Serve the model (single slot — required for the full context window;
#    --slots >= 2 clamps slot_ctx to 2048 on this engine build)
python3 universal_server.py \
  --engine <path>/b70_engine \
  --model  <path>/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf \
  --jinja  <path>/gguf_chat_template.jinja \
  --port 8003 --slots 1 --ctx-size 268288 --kv-cache q8_0

# 2. Unit + dialect tests (no server needed)
python3 test_tools.py          # XML-dialect parser units
python3 test_dual_dialect.py   # both dialects (generated by gen_dual_tests.py)

# 3. Live server battery (server up on :8003)
python3 test_battery.py        # T1-T5: non-stream, stream, XML, JSON, injection, plain-chat

# 4. Benchmarks
python3 fetch_bfcl.py && python3 bfcl_harness.py bfcl_rows_all.json   # BFCL v1 (1,000 rows)
TB_RUN_ID=my-run python3 tb_run.py terminal-bench-core               # Terminal-Bench
```

See [`RECIPE.md`](RECIPE.md) for the full step-by-step recipe and launch-command details.

---

## File guide

| File | Purpose |
|---|---|
| `RECIPE.md` | Full recipe: engine setup, launch command, parser patch, benchmark methodology |
| `universal_server.py` | The patched Arcane universal server (dual-dialect parser) |
| `gguf_chat_template.jinja` | Source-of-truth GGUF chat template (XML dialect + `render_tools` macro) |
| `test_tools.py` | XML-dialect parser unit tests |
| `test_dual_dialect.py` | Dual-dialect tests (generated) |
| `gen_dual_tests.py` | Fragment-based generator for `test_dual_dialect.py` (no literal markers) |
| `fix_tokens.py` | Programmatic marker-repair script (the corruption workaround) |
| `test_battery.py` | Live server battery T1–T5 |
| `fetch_bfcl.py` | Fetches BFCL v1 non-live rows from the HF datasets server |
| `bfcl_harness.py` | BFCL runner + approximate AST scorer |
| `analyze_bfcl.py` | BFCL failure-mode taxonomy |
| `tb_run.py` | Terminal-Bench runner (Terminus2 + LiteLLM) |
| `results/` | Raw benchmark results (BFCL ×3, Terminal-Bench summary) |

---

## Upstream

Shared back to the engine lab:
[steveseguin/b70-optimization-lab — issue #252](https://github.com/steveseguin/b70-optimization-lab/issues/252).

