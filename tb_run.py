"""Terminal Bench runner: Terminus2 agent -> Arcane universal_server on 127.0.0.1:8003.

Usage: tb_run.py [dataset==version] [n_tasks] [task_id1,task_id2,...]
Defaults: terminal-bench-core==0.1.1, all tasks, no id filter.
"""
import json
import os
import sys
from pathlib import Path

# litellm's openai/ provider requires a key; our server ignores it.
os.environ.setdefault("OPENAI_API_KEY", "dummy-key-for-local-server")

from terminal_bench.agents.agent_name import AgentName
from terminal_bench.harness.harness import Harness

dataset = sys.argv[1] if len(sys.argv) > 1 else "terminal-bench-core==0.1.1"
n_tasks = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] != "0" else None
task_ids = sys.argv[3].split(",") if len(sys.argv) > 3 and sys.argv[3] else None

name, _, version = dataset.partition("==")

MODEL = "openai/qwen4-35b-a3b"
API_BASE = "http://127.0.0.1:8003/v1"

harness = Harness(
    output_path=Path("/home/thebaronofsd/arcane-tools/tb_runs"),
    run_id=os.environ.get("TB_RUN_ID", "arcane-qwen4-8003"),
    agent_name=AgentName.TERMINUS_2,
    dataset_name=name,
    dataset_version=version or None,
    model_name=MODEL,
    agent_kwargs={
        "model_name": MODEL,
        "api_base": API_BASE,
        "temperature": 0.7,
    },
    n_concurrent_trials=int(os.environ.get("TB_CONCURRENCY", "4")),
    task_ids=task_ids,
    n_tasks=n_tasks,
    cleanup=False,
)

results = harness.run()

rows = results.results
resolved = sum(1 for r in rows if r.is_resolved)
total = len(rows)
summary = {
    "dataset": dataset,
    "resolved": resolved,
    "total": total,
    "completion_rate_pct": round(100.0 * resolved / total, 1) if total else None,
    "per_task": {r.task_id: bool(r.is_resolved) for r in rows},
}
out = Path("/home/thebaronofsd/arcane-tools/tb_summary.json")
out.write_text(json.dumps(summary, indent=2))
print("TB_SUMMARY " + json.dumps({k: v for k, v in summary.items() if k != "per_task"}))
print("WROTE " + str(out))