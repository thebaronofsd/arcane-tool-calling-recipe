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
---

## Share 2: qwen4exp prefix-cache findings — issue #272 (2026-12-10)

Filed against `steveseguin/b70-optimization-lab`: https://github.com/steveseguin/b70-optimization-lab/issues/272

Measured on arcane-v1.2-universal, Qwen4-35B-A3B UD-Q4_K_XL, single-slot q8_0/mtp2:
- `--cache-save/--cache-load` files are Inkling-2-only; qwen4exp refuses them at
  startup (`ERROR: ... Inkling-2 options (this model's architecture is qwen4exp)`).
- In-memory snapshots: only `Snapshot<Inkling2Graph>::take` exists in the binary;
  qwen4exp never emits snapshot telemetry.
- The serve pipe accepts bare `F` (no `R`) without `needs_reset`, but reports
  `restored=0`, re-evaluates the full prompt, and is 1.5–2.6 s SLOWER on replay
  (22,334-token prefix: 11.91→13.44 s identical, 11.94→14.49 s growing).
- Questions filed: is Qwen4Graph restore planned; is the no-R slowdown expected
  (stale VMM paged-KV pages) or fixable; should bare `F` be rejected with
  `needs_reset` instead of silently re-evaluating.

Full measurements + repro: RECIPE.md §10, commit `046a0db`.

## v2.0-universal field receipt (2026-12-14)

Upstream issue filed with our paired v1.5-vs-v2.0 Terminal-Bench data (45-task pre-registered subset, both community quants), timeout fingerprint (blind-maze-easy / build-tcc-qemu reproduce on both quants), mtp3-adaptive flat result, qwen4exp wide-slot 2048 clamp question, and the swift-export tensor-contract ask (missing linear_attn.in_proj_qkv.q_pack):

**steveseguin/b70-optimization-lab#441** — https://github.com/steveseguin/b70-optimization-lab/issues/441

Prod lane after this report: v2.0 + XeBit4 HF, HostPrefixCache on (7.1s -> 0.06s warm 16k TTFT).
