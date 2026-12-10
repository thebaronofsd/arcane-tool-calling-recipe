import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("us", "/home/thebaronofsd/.hermes/profiles/chat-strix/cache/scratch/arcane-tools/universal_server.py")
us = importlib.util.module_from_spec(spec)
sys.modules["us"] = us
spec.loader.exec_module(us)

# golden tools block per jinja template (lines 56-70)
tools = [{"type": "function", "function": {"name": "get_weather", "description": "Get current weather",
          "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]
block = us.render_qwen4_tools(tools)
assert block.startswith("# Tools\n\nYou may call one or more functions")
assert "<tools>\n" in block and "</tools>\n\nIf you choose to call a function" in block
spec_json = json.loads(block.split("<tools>\n")[1].rsplit("\n</tools>", 1)[0])
assert spec_json["function"]["name"] == "get_weather"

# render_tool_calls shape (template 81-91)
tc = us.render_qwen4_tool_calls([{"id": "x", "type": "function",
    "function": {"name": "get_weather", "arguments": {"city": "Paris", "days": 3}}}])
assert tc == '<tool_call>\n<function=get_weather>\n<parameter=city>\nParis\n</parameter>\n<parameter=days>\n3\n</parameter>\n</function>\n</tool_call>', repr(tc)

# parse roundtrip incl. multiline string param and clean content
out_text = "Sure!\n\n<tool_call>\n<function=get_weather>\n<parameter=city>\nParis\n</parameter>\n<parameter=note>\nline1\nline2\n</parameter>\n</function>\n</tool_call>"
clean, parsed = us.parse_qwen4_tool_calls(out_text)
assert clean == "Sure!", repr(clean)
args = json.loads(parsed[0]["function"]["arguments"])
assert args == {"city": "Paris", "note": "line1\nline2"}, args

# two calls
two = ('<|tool_call 1 ends|>' , )  # noqa placeholder to avoid confusion
two_text = ('<tool_call>\n<function=a>\n<parameter=x>\n1\n</parameter>\n</function>\n</tool_call>'
            '<tool_call>\n<function=b>\n<parameter=y>\n2\n</parameter>\n</function>\n</tool_call>')
c2, p2 = us.parse_qwen4_tool_calls(two_text)
assert len(p2) == 2 and c2 == ""

# splitter across chunk boundary (marker split mid-stream)
sp = us._Qwen4ToolSplitter()
emitted = ""
for piece in ["Hello wor", "ld<tool_ca", "ll>\n<function=a>\n<parameter=x>\n1\n</param", "eter>\n</function>\n</tool_call>", " trailing"]:
    emitted += sp.feed(piece)
tail = sp.feed("") + sp.leftover()
emitted += tail
assert emitted == "Hello world trailing", repr(emitted)
assert "<function=a>" in sp.call_text()
c3, p3 = us.parse_qwen4_tool_calls(sp.call_text())
assert p3 and json.loads(p3[0]["function"]["arguments"]) == {"x": 1}

# segments render (renderer wiring)
segs, stops, st = us._format_qwen4_segments(
    [{"role": "user", "content": "weather in Paris?"},
     {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "function": {"name": "get_weather", "arguments": {"city": "Paris"}}}]},
     {"role": "tool", "tool_call_id": "1", "content": "18C sunny"}],
    "high", True, lambda m: str(m.get("content") or ""), tools=tools)
flat = "".join(s for s, _ in segs)
assert "# Tools" in flat and "<tool_call>" in flat
assert flat.index("get_weather") > flat.index("Reasoning effort")  # tools after effort preamble
assert "18C sunny" in flat
print("ALL TOOL UNIT TESTS PASS:", len(segs), "segments")
