# Lead Agent — Google Sheet saving setup

## Sheet already created

- **Lead Agent Leads** sheet (private; ID kept in `lead_local_config.json`, not in this repo)
- Tab: `Leads`
- Columns: Timestamp (IST), Name, Contact, Business, Leads/month, Note, Source, Demo score, Demo reasons, Status, Next action
- A clearly marked `TEST Lead` row was appended and read back to verify the sheet.

## One browser step still needed for automatic saving

The public demo page cannot write directly to a private Google Sheet. It needs the small Apps Script web app in `google-sheet-webhook.gs` deployed once:

1. Open the sheet above in the Google account that owns it.
2. Go to **Extensions → Apps Script**.
3. Replace the sample code with the full contents of `google-sheet-webhook.gs`, then save.
4. Click **Deploy → New deployment**.
5. Choose **Web app**.
6. Set **Execute as: Me** and **Who has access: Anyone**.
7. Deploy and authorise the script.
8. Copy the Web app URL ending in `/exec`.
9. In `index.html`, paste that URL into:
   `const LEAD_SHEET_ENDPOINT='';`
10. Redeploy the demo to Vercel.
11. Submit one clearly labelled test lead on the live page and confirm a new row appears in `Leads`.

After that, every form submission is sent both ways:

- email through FlowForm to `an.oops@hotmail.com`
- one row in the Google Sheet through Apps Script

The page uses a simple `text/plain` POST with `mode:'no-cors'` for Apps Script, so the browser cannot read the script response. The email result remains readable, and the sheet row is the proof for the sheet path. Do not claim automatic sheet saving is live until the `/exec` URL is inserted, the page is redeployed, and a test row is seen.

## Gumroad leads (added 2026-12-27)

- Existing Gumroad sales/free downloads imported into the same `Leads` tab with Source=`Gumroad` (2 free Dropshipping Guide downloads at import time; no paid sales yet).
- `gumroad_to_sheet.py` syncs new Gumroad sales/downloads into the sheet, deduped by Gumroad sale id stored in the Note column. Safe to re-run.
- Daily cron `gumroad-leads-to-sheet-sync` (approx 9:30-10:00 AM IST) runs it and reports only when new leads land. No follow-up email is sent automatically.

## 8-point lead system (added 2026-12-27)
- `lead_system.py --report`: categorize (Hot/Warm/Cold), assign (Hot->Anoop, round-robin via LEAD_SALESPEOPLE), ack queue, follow-up due (Hot 4h/Warm 24h/Cold 72h), overdue reminders, status tracking, daily report file + `Daily Report` tab. New sheet columns L:P.
- Capture: demo form webhook (live, tested) + Gumroad daily sync. WhatsApp/Instagram capture not live yet (Meta webhook pending).
- Ack: instant on-page at capture; email ack text generated/queued - sending to a real lead needs user approval, never auto-sent.
- Cron `daily-lead-report-reminders` daily ~9:30-10:00 IST: Gumroad sync + process + report + overdue reminder.
- Apps Script file updated to write category/assign/due at capture; deployed web app still runs older short code until redeployed in browser (daily script fills L:P either way).

## Audit update (27 Dec 2026)
- Webhook deployed and form->sheet saving is live (test row verified).
- `google-sheet-webhook.gs` now also does locked dedupe (tenant+contact+source,
  30-day), optional shared-secret auth, webhook log tab and write confirmation.
  The deployed Apps Script still runs the older short code; redeploying the new
  file in the browser is pending. Set the real sheet ID in the deployed copy
  only — the repo copy has a placeholder.
- Business-specific qualification: `config/verticals.json` + `lead_engine.py`.
- Reliability/metrics boundary: `RELIABILITY.md`, `METRICS.md`.

## Audit fix (27 Dec): write confirmation + privacy
- Form now requires a consent tick with a plain privacy notice (stored only
  to reply, never sold, deletion on request).
- Form sends a client `idempotency_key`, then polls
  `?action=verify&key=...&callback=...` (JSONP) on the Apps Script to confirm
  the row landed despite the no-cors POST. Until the updated
  `google-sheet-webhook.gs` is redeployed in Apps Script (real sheet ID only
  in the deployed copy), verify returns nothing and the page honestly says
  "Sheet confirmation is still pending" instead of claiming saved.
