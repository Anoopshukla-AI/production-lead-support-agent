# Reliability — what is handled, what is not verified yet

Status key: **done** = in code and tested locally. **pending** = needs a live
account or a browser deploy step before anyone claims it works.

| Area | Status | How |
|---|---|---|
| Webhook authentication | done in code, secret must be set on deploy | `google-sheet-webhook.gs`: status updates (`update_status`) always require `auth_token` matching Script Property `WEBHOOK_SECRET` and are refused when no secret is set — the n8n idempotency key is derivable from contact+source, so it is not authorisation. n8n sends the token from env `LEAD_SHEET_SECRET`. `REQUIRE_AUTH=true` additionally gates lead writes for server-only deployments. The public demo form cannot hold a secret, so it relies on honeypot + validation + dedupe; never enable REQUIRE_AUTH on that path. The n8n webhook nodes themselves still need Header Auth turned on in the n8n UI before activation. |
| Duplicate prevention, concurrent | done | Tenant + normalized contact + source. The form derives a deterministic idempotency key from those fields; n8n static data is a tenant-namespaced pre-check; the Apps Script re-checks under lock by key AND by same tenant/contact/source within a rolling 30 days, so a resubmit with a fresh key still lands on the existing row. Duplicate branch defined: existing row kept, no second reply, owner told; invalid contact = manual review, never messaged. Tests: 20 concurrent upserts = 1 lead; same contact with a fresh key suppressed in the Apps Script harness. |
| Retry + failure recovery | done (schedule), pending (live) | `lead_engine.retry_delays()` = 2s/4s/8s then owner alert; n8n CRM/notify HTTP nodes retry 3x with 2s waits, then the error branch builds an owner-alert payload and responds `crm_write_failed_retry` — never a silent drop. Lead is written to the sheet before any reply is attempted, so a messaging failure never loses the lead. Not yet exercised against a real CRM outage. |
| CRM write confirmation | done | Webhook returns `{success, duplicate, row, category}` to callers that can read it. The browser form posts `no-cors`, then polls the JSONP `?action=verify` endpoint with its idempotency key (3 tries, 4s timeout each) and only claims "saved and confirmed" when the row is found; otherwise it says confirmation is pending. |
| WhatsApp limits + opt-in | pending | Live WhatsApp is not connected. Before it is: official WhatsApp Business API only, reply inside the 24-hour customer-service window, approved template messages outside it, opt-in captured at ad/form, invalid numbers flagged and never messaged. Meta app is in development mode; app review + real number still required. |
| Logging + monitoring | done, deployed v2 verified 2026-12-27 | Webhook appends to a `Webhook Log` tab (event, tenant, ms) including `lead_written`, `duplicate_suppressed` and `auth_rejected`; error detail stays in the log, callers get a generic message. Daily report (one row per date in the `Daily Report` tab, re-runs update it) + overdue reminders run each morning. No uptime alerting yet — add one before selling managed service. Code changed after the v2 deploy needs a redeploy before it is live; see `AUDIT-2026-12-27.md`. |
| Customer data isolation | done (key design), pending (multi-tenant live) | `tenant_id` is part of every dedupe key and stored per row (column Q); status updates refuse a tenant mismatch; in n8n the env tenant wins over the request body so a caller cannot spoof another tenant; `LeadStore.leads_for` only returns that tenant's rows, tested. One tenant today, and the sheet is still one shared tab: before a second client, separate sheet/CRM per tenant or row-level filtering everywhere, never a shared unfiltered view. |

## Honest boundary

The conversation on the demo page is simulated. The WhatsApp/Instagram
toggle changes the demo interface only; it does not connect live messaging.
Live today: demo form -> email + Google Sheet row, Gumroad daily sync,
categorize/assign/remind/daily report. Not live: WhatsApp/Instagram capture
and replies (Meta webhook + app review pending).

## Pipeline states

NEW → QUALIFIED → OWNER_REVIEW → FOLLOW_UP_DUE → CONTACTED → CONVERTED/LOST.
Derived from recorded fields only (`lead_engine.pipeline_state`): category
assigned = QUALIFIED, ack queued/owner alerted = OWNER_REVIEW, due time
passed while New/Contacted = FOLLOW_UP_DUE, sheet Status Contacted =
CONTACTED, Booked/Won = CONVERTED, Lost = LOST. The daily report counts
leads per pipeline state from the actual sheet rows. CONVERTED and LOST
are terminal; a returning enquiry is a new lead row, deduped against the
30-day window.
