# Lead Agent — demo + v3 workflow

Built against the CopyCompels brief (Rajathi, 27 Dec 2026): inbound acquisition for coaches/consultants.

## Demo
Open `index.html`. You play the lead: Meta ad → WhatsApp or Instagram DM → 3 qualification questions → score/segment → booking slot → reminders. CRM row, follow-up sequence and error log update live. Answer differently on restart and the routing changes (HOT founder call / WARM slot / COLD nurture).

## Requirement → where it is
- Capture: Meta lead ads, WhatsApp, Instagram DM, website form — 3 webhooks, one normalized shape, source/adset tagged
- Engage + qualify: goal, budget, timeline → 0–100 score with reasons, HOT/WARM/COLD segment
- CRM: upsert node (Sheets shown, HubSpot swap), stage + next action on every lead
- Booking: slot offer node (Cal.com shown), confirmation, -1 day and -1 hour reminders
- Follow-up: day-3/day-7 nurture for unbooked, no-show rebook message
- Human handover: owner alert with full transcript, agent pauses
- Tracking: source, channel, score, stage per row — conversion by ad set is a pivot table away
- Error handling: duplicate merged (30-day memory, no second reply), invalid contact flagged not messaged, API failure retries then owner alert, lead is saved before any reply is attempted

## Honest limits
- Demo is a front-end simulation with sample data, not connected to a live WhatsApp number.
- v3 JSON imports into n8n; credential nodes ship disabled. Production needs official WhatsApp Business API + Instagram messaging permissions (Meta app review), CRM credentials, calendar link.
- Qualification scoring in v3 is deterministic keyword pass; free-text answers need the LLM node swap noted in the code.

## Files
- `index.html` — interactive demo, single file, no build step. Lead form posts to FlowForm generic mode (`flowform.to/<inbox>`, no signup/activation; FormSubmit removed 27 Dec 2026 after its activation email never arrived). It also has a Google Sheet save path: paste the Apps Script `/exec` URL into `LEAD_SHEET_ENDPOINT`, redeploy, and each lead is emailed plus appended as a sheet row.
- Google Sheet: **Lead Agent Leads** — https://docs.google.com/spreadsheets/d/19HKbKWlzufrQJAZRQlDYUG1ySWAeOSlEaKotVkJ7m2s/edit (`Leads` tab; test row appended/read back 27 Dec 2026). Automatic saving is not live until the Apps Script web app is deployed and its URL is inserted; see `SETUP-SHEET.md`.
- `google-sheet-webhook.gs` — Apps Script `doPost` that validates/sanitises the lead and appends it to the sheet.
- `lead-agent-leads.xlsx` — Excel copy with the same columns/status list. It is a snapshot/template; the Google Sheet is the live record once the webhook is deployed.
- `lead-agent-v3.json` — importable n8n workflow, 18 nodes
