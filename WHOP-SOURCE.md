# Lead Agent — Whop source (approved 2026-12-28, push pending)

Source identifier: `whop_marketplace` (`whop_source.py`)

Pipeline: discovery records (public Whop listings only) → extract
(business, product, category, profile URL, website) → enrichment
(public email/socials/domain only, missing = UNKNOWN) → scoring
(category fit + product + website + public contact, Hot/Warm/Cold) →
dedupe (email > domain > profile slug, vs existing keys) → CRM/Sheet
CSV rows in `OWNER_REVIEW`, `customer_auto_send: false`, with an
outreach draft a human must approve. Nothing is sent by this code.

Guardrails in code: private community members / customer lists /
email-list exports refused; non-whop.com profiles refused; no invented
contacts.

Open / not verified:
- Whop API authorized seller-discovery access: NOT verified. Input is
  currently a records list (manual export or future API). Do not scrape
  behind login.
- Sheet write: CSV is sheet-ready; wiring into the live Lead Sheet
  webhook needs approval + Apps Script redeploy. Not done.
- Tests: 57/57 (8 new in tests/test_whop_source.py).
