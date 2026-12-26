# AI Lead Recovery System (Lead Agent)

Inbound leads answered, qualified, booked and followed up — for coaches,
agencies and consultants whose ads work but whose replies come six hours late.

Live demo: https://lead-agent-seven-khaki.vercel.app/

## Demo versus real — read this first

- The conversation on the demo page is **simulated, with sample data**. You
  play the lead and watch qualification, routing, booking and failure cases.
- The WhatsApp / Instagram toggle changes the demo interface only. It does
  **not** establish that live messaging is connected.
- Real today: the demo lead form sends email and appends a Google Sheet row;
  Gumroad downloads sync into the same sheet daily; leads are categorized,
  assigned, reminded and reported each morning.
- Not live yet: WhatsApp/Instagram capture and replies. That needs the
  official Meta APIs, app review and a real WhatsApp Business number.
  See `RELIABILITY.md` for the exact boundary.

## How it works

1. Capture — form, Meta lead ads, WhatsApp, Instagram DM; source/ad set tagged.
2. Store — Google Sheet or CRM row written before any reply is attempted.
3. Qualify — business-specific questions, weights and thresholds from
   `config/verticals.json` (fitness coach, real estate, recruitment, marketing agency included).
   A fitness coach and a recruitment consultant never get identical questions.
4. Book or back off — Hot/Warm get slots, Cold gets nurture, never a call push.
5. Follow up — day-3/day-7 (per vertical), no-show rebook, human handover
   with full transcript, owner alert on failure.
6. Report — daily counts by source/status/category, overdue follow-ups.
   Metric definitions in `METRICS.md`; no result is claimed without data.

## Files

- `index.html` — interactive demo, single file, no build step. Lead form
  posts to FlowForm (email) and to the Apps Script sheet webhook.
- `config/verticals.json` — questions, scoring weights, thresholds, booking
  rules, follow-up messages per business type. Edit this per client.
- `lead_engine.py` — config-driven scoring, tenant-scoped dedupe, retry
  backoff, metrics. `tests/` — 31 tests: engine (20-way concurrent duplicate, tenant
  isolation) + workflow structure (core enabled, duplicate branch wired,
  tenant-scoped dedupe, config-driven scoring, JS syntax) + P0 execution
  paths (`test_p0_paths.py` runs the actual n8n code-node JS and Apps Script
  webhook JS in node: duplicate suppressed, invalid contact to manual
  review, CRM success/rejection/failure routing, sheet dedupe + verify).
- `lead-agent-v3.json` — importable n8n workflow (v4 operational core, 26
  nodes). The core runs on import with no credentials: form webhook ->
  tenant-scoped dedupe -> config qualification -> Google Sheets CRM write via
  the Apps Script webhook (retry x3, write confirmed) -> owner notify webhook
  -> acknowledgement/slots payload -> day-3 follow-up. Booking confirmation
  webhook updates CRM status to Booked. Only the two OPTIONAL WhatsApp/
  Instagram send nodes ship disabled, until Meta app review + real number +
  opt-in. Set env vars: `LEAD_SHEET_WEBHOOK_URL`, `LEAD_TENANT_ID`,
  `LEAD_VERTICAL`, `LEAD_BUSINESS_NAME`, `LEAD_OWNER_NOTIFY_URL` (optional).
  Duplicate lead = existing row kept, no second reply, owner told. Invalid
  contact = manual review, never messaged.
- `google-sheet-webhook.gs` — Apps Script capture endpoint: validation,
  honeypot, formula-injection guard, locked dedupe, optional shared-secret
  auth, webhook log, write confirmation. Set `SPREADSHEET_ID` before deploy.
- `SETUP-SHEET.md` — sheet + webhook setup steps.
- `lead-agent-leads.xlsx` — Excel snapshot/template of the lead register.
  The Google Sheet is the live record.
- `lead_system.py` — categorize/assign/ack-queue/remind/daily report on the sheet.
- `gumroad_to_sheet.py` — Gumroad sales/downloads into the sheet, deduped.
- `RELIABILITY.md`, `METRICS.md` — what is handled, what is pending, how
  success will be measured.

Run tests: `python3 -m unittest discover -s tests`

## Offer (prices to test, not established market rates)

| Tier | Customer receives | Price |
|---|---|---|
| Free | Interactive demo + basic workflow JSON | ₹0 |
| Installation | n8n setup and configuration | ₹4,999 |
| Business implementation | CRM, qualification, follow-ups | ₹14,999 |
| Advanced implementation | Multiple channels, calendar, custom logic | ₹29,999 |
| Managed service | Monitoring and maintenance | ₹3,999/month |

The free demo is the sales tool. The implementation is the revenue source.
Flagship of AI Workflow Lab, alongside the AI IT Operations Assistant for
IT teams/MSPs — two solutions, not ten unrelated products.
