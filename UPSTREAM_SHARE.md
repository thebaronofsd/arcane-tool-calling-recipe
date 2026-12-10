# Upstream share draft — steveseguin/b70-optimization-lab

## Title
Tool-calling recipe + benchmarks: Qwen4-35B-A3B GGUF (UD-Q4_K_XL) on Arcane/b70_engine, B70 GPU0

## Body (issue/discussion or PR description)

**Setup.** B70 (GPU0), Arcane engine `arcane-v1.2-universal` (`b70_engine`, arch
`qwen4exp`), GGUF `Qwen4-35B-A3B-UD-Q4_K_XL`, `universal_server_tools.py` OpenAI-compatible
server on `:8003`, `--ctx 268288 --kv q8 --mode balanced --slots 8`.

**What we changed.** Dual-dialect tool-call parser in the universal server:
- XML dialect (`<tool_call><function=...><parameter=...>`) and JSON dialect
  (`<tool_call>{"name":..., "arguments":{...}}`), plus pipe-delimited marker variants
  (`<|tool_call|>`, `<|tool_call>`, etc.) the model emits as raw text.
- `_QWEN4_MARKER_SCRUB_RE = <\|?/?tool_call\|?>` strips stray/duplicated open markers
  before `json.loads` — fixes a real failure mode where the model emits
  `<tool_call><tool_call>{...}` on terse prompts.
- Gated on `is_chat and arch == "qwen4exp" and bool(req["tools"])` — plain chat path
  untouched (regression-guarded).

**Serving gotcha.** With `--slots 8` the engine clamps `slot_ctx` 268288 → 2048
("dense QSA wide limit"); prompts > 2048 tokens get HTTP 400. Agentic harnesses
(Terminal-Bench) need fewer slots / larger per-slot ctx.

**Benchmarks.** (numbers filled in from final run)
- BFCL v1 non-live, 1000 rows (simple/multiple/parallel/parallel_multiple), our harness:
  ...
- Terminal-Bench core 0.1.1 (80 tasks), Terminus2 agent vs `:8003`: ...
- Model-card anchor: Terminal Bench 4.1 = 21.2% (Qwen4-35B-A3B, per official card chart).

**Recipe + harness scripts** attached / in repo.