#!/usr/bin/env python3
"""Minimal JSON-in/JSON-out seller tool template."""

import json
from pathlib import Path


INPUT = Path("/run/input/input.json")
OUTPUT = Path("/run/output/result.json")


def main() -> None:
    request = json.loads(INPUT.read_text(encoding="utf-8"))
    result = {"status": "ok", "request": request}
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
