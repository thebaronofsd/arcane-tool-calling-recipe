"""Repair _QWEN4_MARKERS/_QWEN4_CLOSERS in scratch universal_server.py.

Programmatic assembly per salvage handoff: every marker variant is built from
separate pieces so no literal full marker string ever needs to survive transit
intact. Variants mirror the prior session's regex <\\|?tool_call\\|?> (4 open,
4 close) plus the <|im_end|> turn-terminator from the original single-dialect
patch (apply_patch.py: _QWEN4_CALL_END).
"""
import re

PATH = "/home/thebaronofsd/.hermes/profiles/chat-strix/cache/scratch/arcane-tools/universal_server.py"

TC = "tool_call"
IE = "im_end"

# open variants (all four matched by <\|?tool_call\|?>)
OPEN_PLAIN    = "<"  + TC + ">"
OPEN_PIPE_L   = "<|" + TC + ">"
OPEN_PIPE_R   = "<"  + TC + "|>"
OPEN_PIPE_LR  = "<|" + TC + "|>"
# close variants (all four matched by </\|?tool_call\|?>)
CLOSE_PLAIN   = "</" + TC + ">"
CLOSE_PIPE_L  = "</|" + TC + ">"
CLOSE_PIPE_R  = "</" + TC + "|>"
CLOSE_PIPE_LR = "</|" + TC + "|>"
IM_END        = "<|" + IE + "|>"

MARKERS = (OPEN_PLAIN, OPEN_PIPE_LR, OPEN_PIPE_L, OPEN_PIPE_R)
CLOSERS = (IM_END, CLOSE_PLAIN, CLOSE_PIPE_R, CLOSE_PIPE_LR, CLOSE_PIPE_L)

def emit(name, items):
    return name + " = (" + ", ".join(repr(s) for s in items) + ")\n"

new_block = emit("_QWEN4_MARKERS", MARKERS) + emit("_QWEN4_CLOSERS", CLOSERS)

src = open(PATH, encoding="utf-8").read()
pat = re.compile(r"^_QWEN4_MARKERS = .*\n^_QWEN4_CLOSERS = .*\n", re.M)
m = pat.search(src)
if not m:
    raise SystemExit("FATAL: constant lines not found -- file state changed, aborting")
src2 = src[:m.start()] + new_block + src[m.end():]
open(PATH, "w", encoding="utf-8").write(src2)
print("WROTE block at offset", m.start())
print(new_block)

# ---- verify by reading back from disk, byte-level truth ----
back = open(PATH, encoding="utf-8").read()
mm = re.search(r"^_QWEN4_MARKERS = (.*)$", back, re.M).group(1)
cc = re.search(r"^_QWEN4_CLOSERS = (.*)$", back, re.M).group(1)
got_m = eval(mm)  # tuple literal from the file itself
got_c = eval(cc)
print("MARKERS readback:", [repr(s) for s in got_m])
print("CLOSERS readback:", [repr(s) for s in got_c])
assert got_m == MARKERS, "markers mismatch after write"
assert got_c == CLOSERS, "closers mismatch after write"
assert len(set(got_m)) == len(got_m) and len(set(got_c)) == len(got_c), "duplicates!"
assert OPEN_PLAIN in got_m and CLOSE_PLAIN in got_c
print("lengths m:", [len(s) for s in got_m])
print("lengths c:", [len(s) for s in got_c])
print("FIX_TOKENS OK")