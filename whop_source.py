#!/usr/bin/env python3
"""Whop marketplace as a Lead Agent source.

Public listings only. No private community members, no customer lists,
no scraping behind login. Discovery input is a list of public records
(from Whop API if/when authorized access is verified, or manual export);
this module extracts, enriches (public fields only), scores, dedupes
against existing leads, and emits CRM/Sheet-ready rows.

Outreach is NEVER sent here. Rows land as OWNER_REVIEW with a draft;
a human approves before any message.
"""
import csv
import hashlib
import io
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

SOURCE = "whop_marketplace"

# Categories that fit Build Automations DFY / Lead Agent buyers.
FIT_CATEGORIES = {
    "coaching": 25, "agency": 25, "community": 20, "saas": 20,
    "e-commerce": 15, "ecommerce": 15, "fitness": 15, "real estate": 15,
    "clinic": 15, "education": 15, "course": 15, "trading": 10,
    "finance": 10,
}
PRIVATE_MARKERS = ("members", "customer list", "private community",
                   "discord members", "email list export")


def _clean(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


def _domain(url):
    try:
        host = urlparse(url if "://" in url else f"https://{url}").netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def extract(record):
    """One public Whop listing -> normalized lead candidate. None if private."""
    blob = " ".join(_clean(record.get(k)).lower() for k in record)
    if any(m in blob for m in PRIVATE_MARKERS):
        return None  # refuse private member/customer data, always
    name = _clean(record.get("business_name") or record.get("creator_name")
                  or record.get("name"))
    profile = _clean(record.get("profile_url") or record.get("url"))
    if not name or "whop.com" not in profile:
        return None  # must be a public Whop listing we can point back to
    return {
        "business_name": name,
        "product": _clean(record.get("product") or record.get("product_name")),
        "category": _clean(record.get("category")).lower(),
        "profile_url": profile,
        "website": _clean(record.get("website")),
        "public_email": _clean(record.get("public_email") or record.get("email")).lower(),
        "socials": _clean(record.get("socials") or record.get("social_links")),
        "source": SOURCE,
    }


def enrich(lead):
    """Public-field enrichment only: derive domain, contactability. No lookup
    of private emails/phones; missing stays missing (UNKNOWN, not invented)."""
    lead = dict(lead)
    lead["website_domain"] = _domain(lead["website"]) if lead["website"] else ""
    lead["contactable"] = bool(lead["public_email"] or lead["website"] or lead["socials"])
    lead["contact"] = lead["public_email"] or lead["website_domain"] or lead["profile_url"]
    return lead


def score(lead):
    """0-100 fit score with reasons. Deterministic, no guessed facts."""
    pts, reasons = 0, []
    cat_pts = max((v for k, v in FIT_CATEGORIES.items() if k in lead["category"]),
                  default=5)
    pts += cat_pts; reasons.append(f"category={lead['category'] or 'unknown'} (+{cat_pts})")
    if lead["product"]:
        pts += 15; reasons.append("has paid product (+15)")
    if lead["website"]:
        pts += 20; reasons.append("own website (+20)")
    if lead["public_email"]:
        pts += 25; reasons.append("public business email (+25)")
    elif lead["socials"]:
        pts += 10; reasons.append("public socials only (+10)")
    if lead["profile_url"]:
        pts += 15; reasons.append("public Whop profile (+15)")
    segment = "Hot" if pts >= 70 else "Warm" if pts >= 45 else "Cold"
    return min(pts, 100), segment, reasons


def dedupe_key(lead):
    """Stable identity: public email > website domain > Whop profile slug."""
    ident = (lead.get("public_email") or lead.get("website_domain")
             or urlparse(lead["profile_url"]).path.strip("/").lower())
    return hashlib.sha256(f"{SOURCE}|{ident}".encode()).hexdigest()[:32]


def to_crm_row(lead, captured_at=None):
    captured_at = captured_at or datetime.now(timezone.utc)
    pts, segment, reasons = score(lead)
    return {
        "captured_at": captured_at.isoformat(),
        "source": SOURCE,
        "business_name": lead["business_name"],
        "product": lead["product"],
        "category": lead["category"],
        "profile_url": lead["profile_url"],
        "website": lead["website"] or "UNKNOWN",
        "contact": lead["contact"],
        "public_email": lead["public_email"] or "UNKNOWN",
        "socials": lead["socials"] or "UNKNOWN",
        "score": pts, "segment": segment,
        "score_reasons": "; ".join(reasons),
        "pipeline_state": "OWNER_REVIEW",   # human approves outreach
        "customer_auto_send": False,
        "dedupe_key": dedupe_key(lead),
        "outreach_draft": (
            f"Hi {lead['business_name']} team — saw your "
            f"{lead['product'] or 'offer'} on Whop. We help sellers reply to "
            f"every lead in minutes and follow up automatically. Open to a "
            f"2-minute look at how it'd work for you?"),
    }


def run_pipeline(records, existing_keys=()):
    """Discovery records -> (crm_rows, skipped). Dedupes within batch and
    against existing Lead Agent keys. Never sends anything."""
    seen, rows, skipped = set(existing_keys), [], []
    for rec in records:
        lead = extract(rec)
        if lead is None:
            skipped.append({"record": rec, "reason": "not a public Whop listing / private data refused"})
            continue
        lead = enrich(lead)
        key = dedupe_key(lead)
        if key in seen:
            skipped.append({"record": rec, "reason": "duplicate"})
            continue
        seen.add(key)
        rows.append(to_crm_row(lead))
    rows.sort(key=lambda r: -r["score"])
    return rows, skipped


def rows_to_csv(rows):
    if not rows:
        return ""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
    return buf.getvalue()


if __name__ == "__main__":
    demo = [{"business_name": "Example Coaching", "product": "12-Week Program",
             "category": "coaching", "profile_url": "https://whop.com/example-coaching/",
             "website": "https://example-coaching.com",
             "public_email": "hello@example-coaching.com"}]
    rows, skipped = run_pipeline(demo)
    print(rows_to_csv(rows), "skipped:", skipped)
