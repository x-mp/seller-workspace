#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from pathlib import Path

CONTRACTS = {
    "cost-versions": {"tenant_id","account_id","product_id","cost_type","amount","currency","effective_from","source_ref","status"},
    "supplier-constraints": {"tenant_id","account_id","product_id","supplier_ref","moq_units","box_multiple_units","lead_time_days","safety_stock_days","status"},
}

def main() -> None:
    parser=argparse.ArgumentParser(); parser.add_argument("contract",choices=sorted(CONTRACTS)); parser.add_argument("csv_file",type=Path); parser.add_argument("--tenant",required=True); parser.add_argument("--account",required=True); args=parser.parse_args()
    with args.csv_file.open(newline="",encoding="utf-8-sig") as stream:
        reader=csv.DictReader(stream); missing=CONTRACTS[args.contract]-set(reader.fieldnames or [])
        if missing: raise SystemExit("missing columns: "+", ".join(sorted(missing)))
        count=0
        for line,row in enumerate(reader,2):
            count+=1
            if row["tenant_id"]!=args.tenant or row["account_id"]!=args.account: raise SystemExit(f"scope mismatch at line {line}")
            if row.get("status") not in {"draft","confirmed"}: raise SystemExit(f"invalid status at line {line}")
            if not row.get("product_id") or (args.contract=="cost-versions" and not row.get("source_ref")): raise SystemExit(f"missing identity or source at line {line}")
        if count==0: raise SystemExit("empty import")
    print(f"ok: {count} rows, contract={args.contract}")

if __name__=="__main__": main()
