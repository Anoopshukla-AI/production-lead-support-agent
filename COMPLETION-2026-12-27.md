# Lead Agent completion — 27 Dec 2026 (evening)

## Acceptance
| State | Status |
|---|---|
| Local | DONE — 49/49 tests pass (local + synced clone) |
| Committed | NOT YET — sync package prepared in clone, push needs user approval (push auto-deploys Vercel) |
| Deployed | PARTIAL — demo + Apps Script v2 live (earlier); audit sheet fixes NOT redeployed |
| Live-verified | PARTIAL — form→sheet verified earlier; n8n import + Meta NOT verified |
| Blocked | Push approval, Apps Script redeploy approval, Meta review/number, n8n live import |

Harsh rate: **7.1/10** (unchanged until redeploy + live n8n test).

## Repo sync prepared (Anoopshukla-AI/production-lead-support-agent @26e9bc9)
Missing in repo: `.gitignore`, `tests/test_lead_system.py`.
Stale in repo: METRICS, RELIABILITY, SETUP-SHEET, lead_engine, lead_system,
gumroad_to_sheet, 3 test files. Same: index, README, workflow, webhook,
config, xlsx, audit, package.json.
Sync diff: 11 files, +296/−96 approx. Secret scan clean (only public Apps
Script endpoint in index.html, by design). No lead emails. Excluded:
daily reports, screenshots, lead_local_config.json, old index versions.

## Apps Script redeploy prep (approval par)
1. Sheet account owner Google account, bound script "Lead Sheet Webhook".
2. Paste google-sheet-webhook.gs, set real Sheet ID in deployed copy only.
3. Script Property WEBHOOK_SECRET = long random (chat me kabhi nahi).
4. Deploy new version, SAME /exec URL, access Anyone.
5. Labelled test lead (name TEST) → Sheet row + Webhook Log verify, dashboard count.
6. Status update without secret must fail; with secret must pass.

## n8n import test prep (approval par)
1. Import lead-agent-v3.json (30 nodes) into n8n Cloud buildautomations.
2. Env: LEAD_SHEET_WEBHOOK_URL, LEAD_SHEET_SECRET (=WEBHOOK_SECRET),
   LEAD_TENANT_ID, LEAD_VERTICAL, LEAD_BUSINESS_NAME, LEAD_OWNER_EMAIL.
3. Header Auth ON every webhook node. Production mode + persistent DB (day-3 Wait).
4. Test lead → qualify → sheet row → owner notify → ack payload.
   Duplicate test → no second row. customer_auto_send stays false.
5. WhatsApp/Instagram nodes stay disabled/unwired.

## Meta gaps (live claim kabhi nahi jab tak ye na ho)
- Privacy Policy + Terms/Data Deletion URL, app domain/icon
- Webhook callback URL + verify token → n8n
- Real WhatsApp Business number/WABA (abhi test number)
- App Review/publish, template approval, opt-in capture
- Instagram DM webhook test → Sheet row proof
- Tech Provider enrollment client onboarding ke liye

## Next approval (ek)
"Lead Agent push + Apps Script redeploy karo" — phir labelled test lead verify.
