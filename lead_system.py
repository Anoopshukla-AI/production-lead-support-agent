#!/usr/bin/env python3
"""8-point lead system on the Lead Agent Leads Google Sheet.

1 Capture      : form webhook (index.html -> Apps Script) + Gumroad sync; --capture-test proves it
2 Store        : Leads tab (A:K original, L:P added by this script)
3 Categorize   : Hot / Warm / Cold from demo score, volume, paid/free, source
4 Acknowledge  : instant on-page ack at capture; email ack text generated + queued
                 (sending to a real lead needs user approval, so status stays
                 'Ack queued - approval needed' until sent; never faked as sent)
5 Assign       : Hot -> founder (Anoop); others round-robin over SALESPEOPLE
6 Remind       : Follow-up due per category; overdue list printed + in daily report
7 Track status : Status column (New/Contacted/Booked/Won/Lost/Test) + Last update
8 Daily report : markdown file + 'Daily Report' tab row, counts by source/status/category

Usage:
  python3 lead_system.py --self-test     # offline logic test, no sheet writes
  python3 lead_system.py --process       # categorize/assign/due for all rows, write L:P
  python3 lead_system.py --report        # process + daily report file + sheet tab
  python3 lead_system.py --capture-test  # POST labelled TEST lead to live webhook, then process
Salespeople: LEAD_SALESPEOPLE="Anoop,Name2" (default just Anoop - he is the only seller today)
"""
import json, os, re, subprocess, sys, urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Sheet id/webhook live in lead_local_config.json (gitignored) or env vars,
# never in the public repo.
_LOCAL = {}
_local_path = Path(__file__).parent / "lead_local_config.json"
if _local_path.exists():
    _LOCAL = json.loads(_local_path.read_text())
SID = os.environ.get("LEAD_SHEET_ID", _LOCAL.get("spreadsheet_id", ""))
WEBHOOK = os.environ.get("LEAD_SHEET_WEBHOOK", _LOCAL.get("webhook", ""))
IST = timezone(timedelta(hours=5, minutes=30))
SALESPEOPLE = [s.strip() for s in os.environ.get("LEAD_SALESPEOPLE", "Anoop").split(",") if s.strip()] or ["Anoop"]
NEW_HEADERS = ["Category", "Assigned to", "Ack", "Follow-up due (IST)", "Last update (IST)"]
DUE_HOURS = {"Hot": 4, "Warm": 24, "Cold": 72}
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from lead_engine import pipeline_state


def run(cmd):
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise SystemExit(f"FAILED: {' '.join(cmd[:4])}\n{out.stderr or out.stdout}")
    return out.stdout


def sheet_get(rng):
    raw = run(["/opt/hatch/bin/hatch_gws_cli", "sheets", "spreadsheets", "values", "get",
               "--params", json.dumps({"spreadsheetId": SID, "range": rng})])
    return json.loads(raw).get("values", [])


def sheet_update(rng, values):
    raw = run(["/opt/hatch/bin/hatch_gws_cli", "sheets", "spreadsheets", "values", "update",
               "--params", json.dumps({"spreadsheetId": SID, "range": rng, "valueInputOption": "RAW"}),
               "--json", json.dumps({"values": values})])
    return json.loads(raw).get("updatedRange")


def sheet_append(rng, values):
    raw = run(["/opt/hatch/bin/hatch_gws_cli", "sheets", "spreadsheets", "values", "append",
               "--params", json.dumps({"spreadsheetId": SID, "range": rng, "valueInputOption": "RAW"}),
               "--json", json.dumps({"values": values})])
    return json.loads(raw).get("updates", {}).get("updatedRange")


def pad(row, n=16):
    return (row + [""] * n)[:n]


def parse_ts(s):
    for fmt in ("%Y-%m-%d %H:%M:%S IST", "%Y-%m-%d %H:%M IST", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%m/%d/%Y %H:%M:%S"):
        try:
            return datetime.strptime(s.strip(), fmt).replace(tzinfo=IST)
        except (ValueError, AttributeError):
            pass
    return None


def categorize(row):
    """row = padded A:P. Returns (category, reason)."""
    note, source, score_s, volume = row[5].lower(), row[6].lower(), row[7], row[4].lower()
    try:
        score = float(score_s)
    except (TypeError, ValueError):
        score = None
    if "paid sale" in note:
        return "Hot", "paid Gumroad buyer"
    if score is not None:
        if score >= 70:
            return "Hot", f"demo score {score:.0f}"
        if score >= 40:
            return "Warm", f"demo score {score:.0f}"
        return "Cold", f"demo score {score:.0f}"
    if volume in ("200 to 1,000", "over 1,000"):
        return "Hot", "high lead volume, no demo score"
    if volume == "50 to 200":
        return "Warm", "steady lead volume, no demo score"
    if "free download" in note:
        return "Cold", "free download, no buying signal yet"
    if source in ("instagram", "whatsapp"):
        return "Warm", f"inbound {source} DM"
    return "Warm", "unscored lead - qualify on first reply"


def ack_text(row, category):
    name = row[1].split()[0] if row[1] else "there"
    nxt = {"Hot": "I will reply personally within a few hours with next steps.",
           "Warm": "I will reply within one working day with next steps.",
           "Cold": "I will send a useful starting point within a few days."}[category]
    return (f"Hi {name}, thanks for reaching out to Build Automations. "
            f"Your enquiry is received and noted. {nxt} - Anoop")


def process_rows(rows, now=None):
    """Pure logic: returns (updates L:P per data row, leads list of dicts)."""
    now = now or datetime.now(IST)
    updates, leads, rr = [], [], 0
    for i, raw in enumerate(rows):
        row = pad(raw)
        status = row[9] or "New"
        is_test = status.lower() == "test" or bool(re.search(r"\btest\b", row[1].lower()))
        category, reason = categorize(row)
        if category == "Hot" or len(SALESPEOPLE) == 1:
            assigned = SALESPEOPLE[0]
        else:
            assigned = SALESPEOPLE[rr % len(SALESPEOPLE)]; rr += 1
        captured = parse_ts(row[0]) or now
        # Manual edits in the sheet win: a reassigned owner, a moved due
        # time or a hand-written ack note must survive the daily run.
        if row[12]:  # M Assigned to, already set at capture or by hand
            assigned = row[12]
        manual_due = parse_ts(row[14].replace(" OVERDUE", "")) if row[14] else None
        due = manual_due or captured + timedelta(hours=DUE_HOURS[category])
        overdue = status in ("New", "Contacted") and due < now and not is_test
        due_s = due.strftime("%Y-%m-%d %H:%M IST") + (" OVERDUE" if overdue else "")
        ack = row[13] if row[13] else (
            "On-page ack at capture; email ack queued - approval needed" if not is_test
            else "Test row - no ack")
        updates.append([category, assigned, ack, due_s, now.strftime("%Y-%m-%d %H:%M IST")])
        leads.append(dict(row=i + 2, name=row[1], contact=row[2], source=row[6] or "unknown",
                          status=status, category=category, reason=reason, assigned=assigned,
                          due=due, overdue=overdue, test=is_test, captured=captured,
                          ack=ack, ack_text=ack_text(row, category),
                          pipeline_state=pipeline_state(status, category, overdue,
                                                        ack_queued='queued' in ack)))
    return updates, leads


def daily_report(leads, now=None):
    now = now or datetime.now(IST)
    real = [l for l in leads if not l["test"]]
    today = [l for l in real if l["captured"].date() == now.date()]
    overdue = [l for l in real if l["overdue"]]
    by = lambda key: dict(Counter(l[key] for l in real))
    lines = [f"# Daily lead report - {now.strftime('%Y-%m-%d')} (IST)", "",
             f"- Total leads: {len(real)} | New today: {len(today)}",
             f"- Category: {by('category')}",
             f"- Status: {by('status')}",
             f"- Pipeline: {by('pipeline_state')}",
             f"- Source: {by('source')}",
             f"- Assigned: {by('assigned')}",
             f"- Ack queued (approval needed): {sum(1 for l in real if 'queued' in l['ack'])}",
             f"- Overdue follow-ups: {len(overdue)}",
             f"- Qualified (Hot+Warm): {sum(1 for l in real if l['category'] in ('Hot', 'Warm'))}",
             f"- Booked/Won: {sum(1 for l in real if l['status'] in ('Booked', 'Won'))}",
             "- First-reply time / no-shows / follow-up conversion: not tracked yet "
             "(no reply, booking or follow-up events recorded - see METRICS.md)", ""]
    if overdue:
        lines.append("## Reminders - follow up now")
        for l in sorted(overdue, key=lambda x: x["due"]):
            lines.append(f"- {l['contact']} ({l['category']}, {l['source']}, {l['reason']}) "
                         f"-> {l['assigned']}, due {l['due'].strftime('%Y-%m-%d %H:%M IST')}, status {l['status']}")
        lines.append("")
    if today:
        lines.append("## New today")
        for l in today:
            lines.append(f"- {l['contact']} ({l['category']}, {l['source']}) -> {l['assigned']}")
    summary_row = [now.strftime("%Y-%m-%d"), len(real), len(today),
                   by('category').get('Hot', 0), by('category').get('Warm', 0),
                   by('category').get('Cold', 0), len(overdue),
                   json.dumps(by('source')), json.dumps(by('status'))]
    return "\n".join(lines) + "\n", summary_row


def ensure_columns(need=16):
    raw = run(["/opt/hatch/bin/hatch_gws_cli", "sheets", "spreadsheets", "get",
               "--params", json.dumps({"spreadsheetId": SID,
                                       "fields": "sheets(properties(sheetId,title,gridProperties))"})])
    for s in json.loads(raw)["sheets"]:
        p = s["properties"]
        if p["title"] == "Leads" and p["gridProperties"]["columnCount"] < need:
            run(["/opt/hatch/bin/hatch_gws_cli", "sheets", "spreadsheets", "batchUpdate",
                 "--params", json.dumps({"spreadsheetId": SID}),
                 "--json", json.dumps({"requests": [{"appendDimension": {
                     "sheetId": p["sheetId"], "dimension": "COLUMNS",
                     "length": need - p["gridProperties"]["columnCount"]}}]})])
            print(f"Expanded Leads grid to {need} columns")


def process_sheet(write_report=False):
    if not SID:
        raise SystemExit("LEAD_SHEET_ID not set and lead_local_config.json has no spreadsheet_id")
    ensure_columns()
    rows = sheet_get("Leads!A:P")
    if not rows:
        raise SystemExit("Leads tab empty")
    header = pad(rows[0])
    if header[11:16] != NEW_HEADERS:
        sheet_update("Leads!L1:P1", [NEW_HEADERS])
        print("Added headers L:P:", NEW_HEADERS)
    updates, leads = process_rows(rows[1:])
    for l in leads:  # keep test rows out of dashboard counts
        if l["test"] and l["status"] != "Test":
            sheet_update(f"Leads!J{l['row']}", [["Test"]]); l["status"] = "Test"
    if updates:
        rng = sheet_update(f"Leads!L2:P{1 + len(updates)}", updates)
        print("Processed rows ->", rng)
    for l in leads:
        print(f"row {l['row']}: {l['contact']} | {l['category']} ({l['reason']}) | "
              f"-> {l['assigned']} | due {l['due'].strftime('%Y-%m-%d %H:%M')}"
              f"{' OVERDUE' if l['overdue'] else ''} | {l['status']}")
    if write_report:
        text, summary = daily_report(leads)
        path = HERE / f"daily-lead-report-{datetime.now(IST).strftime('%Y-%m-%d')}.md"
        path.write_text(text)
        print("\n" + text)
        try:
            tabs = sheet_get("'Daily Report'!A1:I1")
        except SystemExit:
            tabs = []
        if not tabs:
            run(["/opt/hatch/bin/hatch_gws_cli", "sheets", "spreadsheets", "batchUpdate",
                 "--params", json.dumps({"spreadsheetId": SID}),
                 "--json", json.dumps({"requests": [{"addSheet": {"properties": {"title": "Daily Report"}}}]})])
            sheet_update("'Daily Report'!A1:I1",
                         [["Date", "Total", "New today", "Hot", "Warm", "Cold", "Overdue", "By source", "By status"]])
        existing = sheet_get("'Daily Report'!A:A")
        dates = [r[0] if r else "" for r in existing]
        if summary[0] in dates:
            row_no = dates.index(summary[0]) + 1
            print("Daily Report tab (updated) ->",
                  sheet_update(f"'Daily Report'!A{row_no}:I{row_no}", [summary]))
        else:
            print("Daily Report tab ->", sheet_append("'Daily Report'!A:I", [summary]))
        print("Report file:", path)
    return leads


def capture_test():
    if not WEBHOOK:
        raise SystemExit("LEAD_SHEET_WEBHOOK not set and lead_local_config.json has no webhook")
    payload = {"name": "TEST Lead System", "contact": "an.oops@hotmail.com",
               "business": "Test - 8 point lead system", "volume": "50 to 200",
               "note": "TEST capture - please ignore", "source": "lead-system test",
               "demo_score": "90", "demo_reasons": "capture test"}
    req = urllib.request.Request(WEBHOOK, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "text/plain;charset=utf-8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        print("Webhook POST status:", r.status)


def self_test():
    now = datetime(2026, 12, 27, 9, 0, tzinfo=IST)
    rows = [
        ["2026-12-27 08:00:00 IST", "Hot Lead", "hot@x.com", "Coach", "50 to 200", "", "lead-agent demo", "90", "", "New", ""],
        ["2026-12-20 08:00:00 IST", "", "free@x.com", "", "", "Free download ($0) - Guide", "Gumroad", "", "", "New", ""],
        ["2026-12-27 08:30:00 IST", "Paid", "paid@x.com", "", "", "Paid sale (USD 39.00) - Kit", "Gumroad", "", "", "New", ""],
        ["2026-12-27 08:45:00 IST", "TEST Lead", "an.oops@hotmail.com", "", "", "", "test", "90", "", "Test", ""],
    ]
    updates, leads = process_rows(rows, now=now)
    assert [l["category"] for l in leads] == ["Hot", "Cold", "Hot", "Hot"], leads
    assert leads[1]["overdue"] and not leads[0]["overdue"]
    assert all(l["assigned"] == "Anoop" for l in leads)
    assert "queued" in leads[0]["ack"] and "Hi Hot" in leads[0]["ack_text"]
    text, summary = daily_report(leads, now=now)
    assert summary[1] == 3 and summary[2] == 2 and summary[6] == 1, summary
    assert "free@x.com" in text
    assert [l["pipeline_state"] for l in leads] == [
        "OWNER_REVIEW", "FOLLOW_UP_DUE", "OWNER_REVIEW", "QUALIFIED"], leads
    latest = process_rows([["2026-12-27 08:00:00 IST", "Latest Fitness", "l@x.com",
                            "Coach", "Over 1,000", "", "form", "", "", "New", ""]],
                          now=now)[1][0]
    assert not latest["test"] and latest["category"] == "Hot", latest
    print("SELF-TEST PASS: categorize/assign/ack-queue/overdue/report logic")
    print(text)


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif "--capture-test" in sys.argv:
        capture_test()
        process_sheet(write_report=True)
    elif "--report" in sys.argv:
        process_sheet(write_report=True)
    else:
        process_sheet()
