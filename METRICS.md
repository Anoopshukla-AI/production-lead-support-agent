# Metrics — definitions first, numbers only when recorded

`lead_engine.compute_metrics()` counts recorded events only. Anything not
tracked returns `None` and is reported as "not tracked yet", never as 0%.

| Metric | Definition | Source event |
|---|---|---|
| Response time | Median seconds, lead captured -> first reply sent | `captured`, `first_reply` |
| Leads captured | Non-test rows in the register | sheet rows |
| Qualified leads | Hot + Warm after config scoring | category column |
| Bookings | Calls/visits actually booked | `booked` |
| No-shows | Booked but did not show; rate = no-shows / bookings | `no_show` |
| Follow-up conversion | Follow-ups that turned into a reply/booking, divided by follow-ups sent | `follow_up_sent`, `follow_up_converted` |

Pipeline counts in the daily report come from the same rows: NEW /
QUALIFIED / OWNER_REVIEW / FOLLOW_UP_DUE / CONTACTED / CONVERTED / LOST,
derived from Status + Category + due time + ack state
(`lead_engine.pipeline_state`). They are counts of recorded leads, not
estimates.

## Current real numbers (27 Dec 2026, recount from the sheet before quoting)

From the Lead Agent Leads sheet, test rows excluded:

- Leads captured: 2 (both Gumroad free downloads, both Cold, both still New)
- Qualified: 0
- Bookings: 0 recorded
- Response time, no-show rate, follow-up conversion: **not tracked yet** —
  no first-reply, booking or follow-up events exist to measure.

No conversion improvement is claimed anywhere until a real customer has
recorded events. The demo proves the flow; it does not prove results.
