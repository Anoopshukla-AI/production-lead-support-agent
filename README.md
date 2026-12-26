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

1. Capture — form webhook today; WhatsApp/Instagram relay webhooks exist in
   the workflow but stay unwired until Meta review clears. Source/ad set tagged.
2. Store — Google Sheet or CRM row written before any reply is attempted.
3. Qualify — business-specific questions, weights and thresholds from
   `config/verticals.json` (fitness coach, real estate, recruitment, marketing agency included).
   A fitness coach and a recruitment consultant never get identical questions.
4. Book or back off — Hot/Warm get slots, Cold gets nurture, never a call push.
5. Follow up — on day 3 the workflow raises an owner task with the follow-up
   text ready (`customer_auto_send:false`); it never messages the customer on
   its own. Per-vertical cadence beyond day 3, reminders and no-show rebook
   are config for a client build once a messaging channel is live, not
   behaviour of the importable core. Owner alert on failure.
6. Report — daily counts by source/status/category, overdue follow-ups.
   Metric definitions in `METRICS.md`; no result is claimed without data.

## Files

- `index.html` — interactive demo, single file, no build step. Lead form
  posts to FlowForm (email) and to the Apps Script sheet webhook.
- `config/verticals.json` — questions, scoring weights, thresholds, booking
  rules, follow-up messages per business type. Edit this per client.
- `lead_engine.py` — config-driven scoring, tenant-scoped dedupe, retry
  backoff, metrics, and the pipeline state machine
  (NEW → QUALIFIED → OWNER_REVIEW → FOLLOW_UP_DUE → CONTACTED →
  CONVERTED/LOST; sheet Status values map onto it, see `METRICS.md`).
  `tests/` — 49 tests: engine 12 (20-way concurrent duplicate, tenant
  isolation, pipeline transitions) + lead-system 5 (categorize, manual sheet
  edits surviving the daily run) + workflow structure 16 (core enabled,
  duplicate branch wired, node count matches public claims, JS syntax) +
  P0 execution paths 16 (`test_p0_paths.py` runs the actual n8n code-node JS
  and Apps Script webhook JS in node: duplicate suppressed incl. same
  contact with a fresh key, invalid contact to manual review, CRM
  success/rejection/failure routing, status update refused without the
  shared secret, sheet dedupe + verify).
- `lead-agent-v3.json` — importable n8n workflow (v4 operational core,
  30 nodes: 29 functional + setup sticky; 27 functional nodes enabled, the
  two OPTIONAL WhatsApp/Instagram send nodes disabled and unwired until
  Meta app review + real number + opt-in). No credential nodes, but env
  vars are required: `LEAD_SHEET_WEBHOOK_URL`, `LEAD_SHEET_SECRET` (matches
  the Apps Script `WEBHOOK_SECRET`; booking status updates are refused
  without it), `LEAD_TENANT_ID`, `LEAD_VERTICAL`, `LEAD_BUSINESS_NAME`,
  `LEAD_OWNER_NOTIFY_URL` (optional). Env tenant/vertical win over request
  body values. Turn on Header Auth on the webhook nodes before activating,
  and run in production mode with a persistent database or the day-3 Wait
  will not resume reliably. Flow: form webhook -> tenant-scoped dedupe ->
  config qualification -> Google Sheets CRM write via the Apps Script
  webhook (retry x3, 2s apart, write confirmed) -> owner notify webhook ->
  acknowledgement/slots payload (response carries the lead's
  `idempotency_key` for the booking call) -> day-3 follow-up owner task.
  Booking confirmation webhook updates CRM status to Booked. Duplicate
  lead = existing row kept, no second reply, owner told. Invalid contact =
  manual review, never messaged. Not yet verified by a live n8n import.
- `google-sheet-webhook.gs` — Apps Script capture endpoint: validation,
  honeypot, formula-injection guard, locked dedupe (idempotency key plus
  same tenant/contact/source within 30 days), shared-secret auth on status
  updates, webhook log, JSONP write confirmation. Set `SPREADSHEET_ID` and
  the `WEBHOOK_SECRET` Script Property in the deployed copy only.
- `SETUP-SHEET.md` — sheet + webhook setup steps.
- `lead-agent-leads.xlsx` — Excel template of the lead register (contains
  one clearly marked TEST row). The Google Sheet is the live record.
- `lead_system.py` — categorize/assign/ack-queue/remind/daily report on the sheet.
- `gumroad_to_sheet.py` — Gumroad sales/downloads into the sheet, deduped.
- `RELIABILITY.md`, `METRICS.md` — what is handled, what is pending, how
  success will be measured.

Run tests: `python3 -m unittest discover -s tests`
Production audit, defect register and honest scores: `AUDIT-2026-12-27.md`.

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
