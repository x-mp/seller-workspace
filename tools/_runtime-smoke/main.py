#!/usr/bin/env python3
import json
from pathlib import Path


input_path = Path("/run/input/input.json")
output_path = Path("/run/output/result.json")
counter_path = Path("/state/run-count.txt")

payload = json.loads(input_path.read_text(encoding="utf-8"))
count = int(counter_path.read_text(encoding="utf-8")) + 1 if counter_path.exists() else 1
counter_path.write_text(str(count), encoding="utf-8")
output_path.write_text(
    json.dumps({"status": "ok", "run_count": count, "input": payload}, indent=2),
    encoding="utf-8",
)
