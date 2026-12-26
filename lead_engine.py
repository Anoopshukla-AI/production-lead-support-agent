#!/usr/bin/env python3
"""Config-driven qualification, dedupe and metrics for Lead Agent.

The demo page and the n8n workflow show the conversation. This module is the
part that must not change per client: scoring reads config/verticals.json,
dedupe is tenant-scoped, and metrics only count events that were recorded.
"""
import hashlib
import json
import re
import statistics
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

CONFIG_PATH = Path(__file__).parent / "config" / "verticals.json"


def load_verticals(path=CONFIG_PATH):
    data = json.loads(Path(path).read_text())
    for name, vertical in data["verticals"].items():
        top = sum(max(q["options"].values()) for q in vertical["questions"])
        if top != 100:
            raise ValueError(f"{name}: question weights top out at {top}, not 100")
        if not 0 < vertical["thresholds"]["warm"] < vertical["thresholds"]["hot"] <= 100:
            raise ValueError(f"{name}: thresholds must be 0 < warm < hot <= 100")
    return data["verticals"]


def qualify(verticals, vertical_name, answers):
    """answers: {question_id: option_key}. Unknown answers score 0, never guessed."""
    if vertical_name not in verticals:
        raise KeyError(f"unknown vertical: {vertical_name}")
    vertical = verticals[vertical_name]
    score, reasons = 0, []
    for question in vertical["questions"]:
        picked = answers.get(question["id"])
        points = question["options"].get(picked, 0)
        score += points
        reasons.append(f"{question['id']}={picked or 'unanswered'} (+{points})")
    if score >= vertical["thresholds"]["hot"]:
        segment = "Hot"
    elif score >= vertical["thresholds"]["warm"]:
        segment = "Warm"
    else:
        segment = "Cold"
    booking = vertical["booking"][segment.lower()]
    return {"vertical": vertical_name, "score": score, "segment": segment,
            "reasons": reasons, "booking_action": booking,
            "slots": vertical["booking"]["slots"] if booking != "no_call_nurture"
                     and booking != "no_visit_nurture" else [],
            "follow_up": vertical["follow_up"]}


def normalize_contact(contact):
    contact = (contact or "").strip().lower()
    if "@" in contact:
        return contact
    digits = re.sub(r"\D", "", contact)
    return digits[-10:] if len(digits) >= 10 else digits


def dedupe_key(tenant_id, contact, source, captured_at, window_days=30):
    """Same person, same tenant, same channel, same 30-day bucket = one lead.

    Tenant is in the key on purpose: two businesses must never merge each
    other's leads, and one tenant's key reveals nothing about another's.
    """
    bucket = int(captured_at.timestamp()) // (window_days * 86400)
    raw = f"{tenant_id}|{normalize_contact(contact)}|{(source or '').strip().lower()}|{bucket}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


class LeadStore:
    """Thread-safe in-memory stand-in for the CRM write.

    Production uses the Sheet/CRM upsert; the contract is the same:
    first write wins, concurrent duplicates return the existing lead id
    instead of creating a second row or sending a second reply.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._by_key = {}

    def upsert(self, tenant_id, lead, captured_at):
        key = dedupe_key(tenant_id, lead["contact"], lead.get("source", ""), captured_at)
        with self._lock:
            existing = self._by_key.get(key)
            if existing:
                return existing["lead_id"], False
            lead_id = f"{tenant_id}-{len(self._by_key) + 1:04d}"
            self._by_key[key] = {"lead_id": lead_id, "tenant_id": tenant_id, **lead}
            return lead_id, True

    def leads_for(self, tenant_id):
        with self._lock:
            return [dict(row) for row in self._by_key.values()
                    if row["tenant_id"] == tenant_id]


def retry_delays(attempts=3, base_seconds=2):
    """Backoff schedule for CRM/webhook writes: 2s, 4s, 8s, then owner alert."""
    return [base_seconds * (2 ** i) for i in range(attempts)]


def compute_metrics(leads, events):
    """Only recorded facts. Missing tracking returns None, not a made-up 0%.

    leads:  dicts with segment/status (Test rows already excluded by caller)
    events: dicts with kind in captured/first_reply/booked/no_show/follow_up_sent/
            follow_up_converted, and at (datetime) where timing matters
    """
    captured = {e["lead_id"]: e["at"] for e in events if e["kind"] == "captured"}
    reply_seconds = [
        (e["at"] - captured[e["lead_id"]]).total_seconds()
        for e in events
        if e["kind"] == "first_reply" and e["lead_id"] in captured
    ]
    booked = sum(1 for e in events if e["kind"] == "booked")
    no_shows = sum(1 for e in events if e["kind"] == "no_show")
    follow_ups = sum(1 for e in events if e["kind"] == "follow_up_sent")
    follow_up_wins = sum(1 for e in events if e["kind"] == "follow_up_converted")
    return {
        "leads_captured": len(leads),
        "qualified_hot_warm": sum(1 for l in leads if l.get("segment") in ("Hot", "Warm")),
        "bookings": booked,
        "no_shows": no_shows,
        "no_show_rate": (no_shows / booked) if booked else None,
        "median_first_reply_seconds": statistics.median(reply_seconds) if reply_seconds else None,
        "follow_up_conversion": (follow_up_wins / follow_ups) if follow_ups else None,
    }


if __name__ == "__main__":
    verticals = load_verticals()
    for name in verticals:
        print(name, qualify(verticals, name, {}))
    print("config OK:", ", ".join(sorted(verticals)))
