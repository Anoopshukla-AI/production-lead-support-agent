# Lead Agent — Google Sheet saving setup

## Current state (27 Dec 2026)

- **Lead Agent Leads** sheet is live (private; ID kept in
  `lead_local_config.json`, not in this repo). Tab `Leads`, columns A:K lead
  record, L:P category/assigned/ack/due/last-update, Q:S tenant,
  idempotency key, captured-at ISO. `Webhook Log` and `Daily Report` tabs
  are written by the webhook and `lead_system.py`.
- Apps Script v2 is deployed at the `/exec` URL in `index.html`; a form
  submission was verified end to end (sheet row + `lead_written` log entry).
  The form posts to FlowForm (email) and the sheet webhook, then polls the
  JSONP verify endpoint before claiming the row is saved.
- **Redeploy needed after the 27 Dec production audit**: the repo copy of
  `google-sheet-webhook.gs` changed after v2 (contact-level dedupe, secret
  required for status updates, generic error responses). Paste the new file
  into the deployed Apps Script, keep the real `SPREADSHEET_ID` in that copy
  only, set Script Property `WEBHOOK_SECRET`, and deploy a new version at
  the same URL. Do **not** set `REQUIRE_AUTH=true` — the public form cannot
  send a token. Until redeployed, the live endpoint is v2 behaviour.
- Gumroad sales/free downloads sync into the same tab daily
  (`gumroad_to_sheet.py`, deduped by Gumroad sale id in the Note column,
  safe to re-run). No follow-up email is sent automatically.
- `lead_system.py --report` each morning: categorize (Hot/Warm/Cold),
  assign (sheet assignment wins; otherwise Hot → Anoop, round-robin via
  `LEAD_SALESPEOPLE`), ack queue (sending needs user approval, never
  auto-sent, never faked as sent), follow-up due (Hot 4h / Warm 24h /
  Cold 72h; a hand-moved due time in the sheet wins), overdue reminders,
  pipeline-state counts, daily report file + one `Daily Report` row per
  date. WhatsApp/Instagram capture is not live yet (Meta review pending).

## Fresh setup (new sheet / new client)

1. Create the sheet with a `Leads` tab and the A:K headers above.
2. **Extensions → Apps Script**, paste `google-sheet-webhook.gs`, set
   `SPREADSHEET_ID` to the sheet's ID in this deployed copy only.
3. Script Properties: set `WEBHOOK_SECRET` to a long random value. Leave
   `REQUIRE_AUTH` unset for a public form; set it to `true` only when every
   caller is a server that sends `auth_token`.
4. **Deploy → New deployment → Web app**, Execute as: Me, Who has access:
   Anyone. Authorise, copy the `/exec` URL.
5. Put that URL in `index.html` as `LEAD_SHEET_ENDPOINT`, and in n8n as
   `LEAD_SHEET_WEBHOOK_URL` with `LEAD_SHEET_SECRET` matching step 3.
6. Submit one clearly labelled TEST lead and confirm the row, the
   `lead_written` log entry, and the form's "saved and confirmed" message.
   Do not claim sheet saving is live before that row is seen.
