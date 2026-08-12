#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


def health(name: str, base_url: str) -> dict[str, object]:
    url = base_url.rstrip("/") + "/health"
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=5) as response:
            payload = response.read().decode("utf-8")
            try:
                detail: object = json.loads(payload)
            except json.JSONDecodeError:
                detail = payload
            return {"name": name, "status": "ok", "url": url, "detail": detail}
    except (OSError, urllib.error.URLError) as exc:
        return {"name": name, "status": "unavailable", "url": url,
                "error": type(exc).__name__}


def main() -> None:
    services = [
        health("data-platform", os.getenv("DATA_PLATFORM_URL", "http://127.0.0.1:8080")),
        health("memory", os.getenv("MEMORY_API_URL", "http://127.0.0.1:8090")),
    ]
    print(json.dumps({"services": services}, ensure_ascii=False, indent=2))
    if any(item["status"] != "ok" for item in services):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
