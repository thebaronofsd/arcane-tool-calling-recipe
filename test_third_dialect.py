"""Third-dialect (name-tag form) parser tests. Verbatim samples from live leaks
2026-12-10 (results/third-dialect-20261210/leaks_verbatim.json) plus spec forms.
Tag literals assembled from fragments (transport eats complete tag literals)."""
import importlib.util, json, os, sys, tempfile
os.environ.setdefault("QWEN4_LEAK_JOURNAL", os.path.join(tempfile.gettempdir(), "third_dialect_test_journal.jsonl"))
spec = importlib.util.spec_from_file_location("us", os.path.join(os.path.dirname(os.path.abspath(__file__)), "universal_server.py"))
us = importlib.util.module_from_spec(spec)
sys.modules["us"] = us
spec.loader.exec_module(us)
parse = us.parse_qwen4_tool_calls

def t(x):
    return "<" + x + ">"

MK, MC = t("tool_call"), t("/tool_call")

# T1: verbatim live leak — closed block, name-tag + parameter= hybrid
s1 = (MK + "terminal>" + "\n" + t("parameter=command") + "\ntail -n 10 /var/log/syslog\n"
      + t("/parameter") + "\n" + t("/function") + "\n" + MC)
clean, calls = parse(s1)
assert calls and calls[0]["function"]["name"] == "terminal", calls
assert json.loads(calls[0]["function"]["arguments"]) == {"command": "tail -n 10 /var/log/syslog"}
assert clean == "", repr(clean)

# T4: bare <param> pairs (no parameter=), closed block
s4 = MK + "terminal>" + "\n" + t("command") + "ls -la /tmp" + t("/command") + "\n" + MC
clean, calls = parse(s4)
assert calls and calls[0]["function"]["name"] == "terminal", calls
assert json.loads(calls[0]["function"]["arguments"]) == {"command": "ls -la /tmp"}
assert clean == "", repr(clean)

# T5: prose guard — no false call from prose inside markers
s5 = MK + "The user wants to list files, so I will proceed." + MC
clean, calls = parse(s5)
assert calls is None, calls
assert clean == s5

# T6: dialect-1 regression — closed XML block unchanged
d1 = (MK + "\n<function=get_weather>" + "\n" + t("parameter=city") + "\nParis\n"
      + t("/parameter") + "\n" + t("/function") + "\n" + MC)
clean, calls = parse(d1)
assert calls and json.loads(calls[0]["function"]["arguments"]) == {"city": "Paris"}
assert clean == ""

# T2: verbatim live leak — unclosed marker, function= body
s2 = (MK + "\n<function=terminal>" + "\n" + t("parameter=command")
      + "\nlsof -i :8003\n" + t("/parameter") + "\n" + t("/function"))
clean, calls = parse(s2)
assert calls and calls[0]["function"]["name"] == "terminal", calls
assert json.loads(calls[0]["function"]["arguments"]) == {"command": "lsof -i :8003"}
assert clean == "", repr(clean)

# T3: verbatim live leak — unclosed marker, bare name tag, empty body
s3 = MK + "terminal>" + "\n" + t("/terminal")
clean, calls = parse(s3)
assert calls and calls[0]["function"]["name"] == "terminal", calls
assert json.loads(calls[0]["function"]["arguments"]) == {}
assert clean == "", repr(clean)

# T7: contamination recovery — unparseable junk turn does not block the next parse
junk = MK + "totally not a call just words" + MC
cj, kj = parse(junk)
assert kj is None and cj == junk
real = (MK + "\n<function=terminal>" + "\n" + t("parameter=command") + "\nuptime\n"
        + t("/parameter") + "\n" + t("/function") + "\n" + MC)
cj2, kj2 = parse(junk + "\n" + real)
assert kj2 and kj2[0]["function"]["name"] == "terminal", kj2
assert json.loads(kj2[0]["function"]["arguments"]) == {"command": "uptime"}
assert "totally not a call" in cj2, repr(cj2)
assert t("function") not in cj2 and t("parameter=command") not in cj2, repr(cj2)

# T8: leak journal — unparseable markup is journaled, never silently swallowed
import tempfile
jpath = os.path.join(tempfile.gettempdir(), "t8_leak_journal.jsonl")
os.environ["QWEN4_LEAK_JOURNAL"] = jpath
if os.path.exists(jpath):
    os.remove(jpath)
parse(junk)
assert os.path.exists(jpath), "journal not written"
entry = json.loads(open(jpath).readlines()[-1])
assert "totally not a call" in entry["raw"], entry
os.remove(jpath)
os.environ.pop("QWEN4_LEAK_JOURNAL", None)

print("ALL THIRD-DIALECT TESTS PASS")
