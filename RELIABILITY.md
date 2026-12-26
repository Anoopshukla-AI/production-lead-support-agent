# Reliability — what is handled, what is not verified yet

Status key: **done** = in code and tested locally. **pending** = needs a live
account or a browser deploy step before anyone claims it works.

| Area | Status | How |
|---|---|---|
| Webhook authentication | done, pending enable | `google-sheet-webhook.gs`: set Script Properties `WEBHOOK_SECRET` + `REQUIRE_AUTH=true` for server callers (n8n/Meta relay) and send `auth_token`. The public demo form cannot hold a secret, so it relies on honeypot + validation + dedupe. Never enable REQUIRE_AUTH on the public form path. |
| Duplicate prevention, concurrent | done | Dedupe key = tenant + normalized contact + source + 30-day bucket (`lead_engine.dedupe_key`, same scheme in Apps Script and n8n; n8n static data is tenant-namespaced pre-check, Sheets lock is the truth). Duplicate branch defined: existing row kept, no second reply, owner told; invalid contact = manual review, never messaged. Test: 20 concurrent upserts = 1 lead. |
| Retry + failure recovery | done (schedule), pending (live) | `lead_engine.retry_delays()` = 2s/4s/8s then owner alert; n8n CRM/notify HTTP nodes retry 3x with 2s waits, then the error branch builds an owner-alert payload and responds `crm_write_failed_retry` — never a silent drop. Lead is written to the sheet before any reply is attempted, so a messaging failure never loses the lead. Not yet exercised against a real CRM outage. |
| CRM write confirmation | done | Webhook returns `{success, duplicate, row, category}` to callers that can read it. Browser form posts `no-cors` and cannot read the reply; there the sheet row + FlowForm email are the proof. |
| WhatsApp limits + opt-in | pending | Live WhatsApp is not connected. Before it is: official WhatsApp Business API only, reply inside the 24-hour customer-service window, approved template messages outside it, opt-in captured at ad/form, invalid numbers flagged and never messaged. Meta app is in development mode; app review + real number still required. |
| Logging + monitoring | done, pending deploy | Webhook appends to a `Webhook Log` tab (event, tenant, ms) including `duplicate_suppressed` and `auth_rejected`. Daily report + overdue reminders run each morning. No uptime alerting yet — add one before selling managed service. |
| Customer data isolation | done (key design), pending (multi-tenant live) | `tenant_id` is part of every dedupe key and stored per row (column Q); `LeadStore.leads_for` only returns that tenant's rows, tested. One tenant today. Before a second client: separate sheet/CRM per tenant or row-level filtering everywhere, never a shared unfiltered view. |

## Honest boundary

The conversation on the demo page is simulated. The WhatsApp/Instagram
toggle changes the demo interface only; it does not connect live messaging.
Live today: demo form -> email + Google Sheet row, Gumroad daily sync,
categorize/assign/remind/daily report. Not live: WhatsApp/Instagram capture
and replies (Meta webhook + app review pending).
