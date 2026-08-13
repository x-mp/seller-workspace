#!/usr/bin/env python3
"""Show machine facts and seller-confirmed onboarding gaps without guessing."""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

import yaml


ROOT = Path(__file__).resolve().parents[1]
workspace = yaml.safe_load((ROOT / "workspace.yaml").read_text(encoding="utf-8"))
onboarding = yaml.safe_load((ROOT / "business/onboarding.yaml").read_text(encoding="utf-8"))
tenant = workspace["tenant_id"]
account = workspace["accounts"][0]["account_id"]
connection = workspace["connections"]["data_platform"]
base_url = os.environ.get(connection["url_env"], connection["default_url"]).rstrip("/")
http = build_opener(ProxyHandler({}))


def get(path: str) -> object | None:
    try:
        with http.open(f"{base_url}{path}", timeout=10) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise


query = urlencode({"tenant_id": tenant, "account_id": account})
try:
    coverage = get(f"/business-foundation/coverage?{query}")
    business_map = get(f"/business-foundation/business-maps/current?{query}")
except (URLError, TimeoutError) as exc:
    raise SystemExit(f"Data Platform unavailable: {exc}")

result = {
    "tenant_id": tenant,
    "account_id": account,
    "owner_interview_status": onboarding["owner_interview"]["status"],
    "business_map_present": business_map is not None,
    "confirmed_product_briefs": coverage["confirmed_product_briefs"],
    "product_brief_coverage": coverage["product_brief_coverage"],
    "products_with_effective_cost": coverage["products_with_effective_cost"],
    "cost_coverage": coverage["cost_coverage"],
    "next_owner_action": onboarding["next_owner_action"],
}
print(json.dumps(result, ensure_ascii=False, indent=2))
