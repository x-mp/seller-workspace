#!/usr/bin/env python3
"""Compare supplied marketplace-card facts without network access or inference."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import median


INPUT = Path("/run/input/input.json")
OUTPUT = Path("/run/output/result.json")


def ratio(value: float, baseline: float) -> float | None:
    return round(value / baseline, 4) if baseline else None


def compare(payload: dict) -> dict:
    focal = payload["focal"]
    competitors = payload["competitors"]
    peer_prices = [item["price"] for item in competitors]
    peer_ratings = [item["rating"] for item in competitors]
    peer_reviews = [item["reviews"] for item in competitors]
    peer_images = [item["images"] for item in competitors]
    peer_attributes = [item["filled_attributes"] for item in competitors]
    benchmarks = {
        "competitor_count": len(competitors),
        "median_price": median(peer_prices),
        "median_rating": median(peer_ratings),
        "median_reviews": median(peer_reviews),
        "median_images": median(peer_images),
        "median_filled_attributes": median(peer_attributes),
    }
    gaps = []
    checks = (
        ("rating", focal["rating"], benchmarks["median_rating"], "higher"),
        ("reviews", focal["reviews"], benchmarks["median_reviews"], "higher"),
        ("images", focal["images"], benchmarks["median_images"], "higher"),
        (
            "filled_attributes",
            focal["filled_attributes"],
            benchmarks["median_filled_attributes"],
            "higher",
        ),
    )
    for metric, actual, benchmark, direction in checks:
        if actual < benchmark:
            gaps.append({
                "metric": metric,
                "actual": actual,
                "benchmark": benchmark,
                "difference": round(actual - benchmark, 4),
                "preferred_direction": direction,
            })
    price_index = ratio(focal["price"], benchmarks["median_price"])
    return {
        "status": "ok",
        "focal_id": focal["id"],
        "benchmarks": benchmarks,
        "focal_metrics": {
            "price": focal["price"],
            "price_to_competitor_median": price_index,
            "rating": focal["rating"],
            "reviews": focal["reviews"],
            "images": focal["images"],
            "filled_attributes": focal["filled_attributes"],
        },
        "observable_gaps": gaps,
        "limitations": [
            "Competitors are accepted as supplied and are not independently validated.",
            "The comparison does not infer causality or recommend a cabinet mutation.",
        ],
    }


def main() -> None:
    payload = json.loads(INPUT.read_text(encoding="utf-8"))
    OUTPUT.write_text(
        json.dumps(compare(payload), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
