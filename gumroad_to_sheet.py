#!/usr/bin/env python3
"""Sync Gumroad sales/free downloads into the Lead Agent Leads Google Sheet.

- Reads sales via the connected Gumroad MCP CLI (no credentials handled here).
- Reads existing sheet rows and dedupes on the Gumroad sale id stored in Note.
- Appends only new leads. Safe to run repeatedly (idempotent).
Usage: python3 gumroad_to_sheet.py [--dry-run]
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

_local = Path(__file__).parent / "lead_local_config.json"
SPREADSHEET_ID = os.environ.get(
    "LEAD_SHEET_ID",
    json.loads(_local.read_text()).get("spreadsheet_id", "") if _local.exists() else "")
IST = timezone(timedelta(hours=5, minutes=30))
DRY_RUN = "--dry-run" in sys.argv


def run(cmd):
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise SystemExit(f"FAILED: {' '.join(cmd[:3])}...\n{out.stderr or out.stdout}")
    return out.stdout


def gumroad_sales():
    sales, cursor = [], None
    while True:
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        raw = run(["/opt/hatch/bin/gumroad-mcp", "call-tool", "--name", "list_sales",
                   "--arguments-json", json.dumps(args)])
        data = json.loads(raw).get("structuredContent", {})
        sales += data.get("sales", [])
        cursor = data.get("next_cursor")
        if not cursor:
            return sales


def existing_sale_ids():
    raw = run(["/opt/hatch/bin/hatch_gws_cli", "sheets", "spreadsheets", "values", "get",
               "--params", json.dumps({"spreadsheetId": SPREADSHEET_ID, "range": "Leads!A:K"})])
    rows = json.loads(raw).get("values", [])
    ids = set()
    for row in rows[1:]:
        note = row[5] if len(row) > 5 else ""
        if "Gumroad sale " in note:
            ids.add(note.rsplit("Gumroad sale ", 1)[1].strip())
    return ids


def safe_cell(value):
    text = str(value or "")
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def to_row(sale):
    created = datetime.fromisoformat(sale["created_at"].replace("Z", "+00:00")).astimezone(IST)
    price = (sale.get("price_cents") or 0) / 100
    kind = "Free download ($0)" if price == 0 else f"Paid sale ({sale.get('currency','usd').upper()} {price:.2f})"
    note = (f"{kind} - {sale.get('product_name','')} | {sale.get('country','')} | "
            f"Gumroad sale {sale['id']}")
    return [created.strftime("%Y-%m-%d %H:%M:%S IST"), "", safe_cell(sale.get("email", "")), "", "",
            safe_cell(note), "Gumroad", "", "", "New",
            "Follow up - free download" if price == 0 else "Thank buyer / upsell setup"]


def main():
    if not SPREADSHEET_ID:
        raise SystemExit("LEAD_SHEET_ID not set and lead_local_config.json has no spreadsheet_id")
    sales = gumroad_sales()
    seen = existing_sale_ids()
    new_rows = [to_row(s) for s in sales if s["id"] not in seen]
    print(f"Gumroad sales: {len(sales)} | already in sheet: {len(sales)-len(new_rows)} | new: {len(new_rows)}")
    if not new_rows:
        return
    if DRY_RUN:
        print(json.dumps(new_rows, indent=2))
        return
    raw = run(["/opt/hatch/bin/hatch_gws_cli", "sheets", "spreadsheets", "values", "append",
               "--params", json.dumps({"spreadsheetId": SPREADSHEET_ID, "range": "Leads!A:K",
                                       "valueInputOption": "RAW"}),
               "--json", json.dumps({"values": new_rows})])
    print("Appended:", json.loads(raw).get("updates", {}).get("updatedRange"))


if __name__ == "__main__":
    main()
