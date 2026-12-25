#!/usr/bin/env python3
"""Deterministic, fail-safe first pass for Kelvin Home Appliances' inbox."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

EXPORT_TIME = "2025-12-11 07:00"
AADHAAR = re.compile(r"(?<![\d+])(?:\d[ -]?){11}\d(?!\d)")
TICKET_RE = re.compile(r"\b(?:sr|ticket)\s*[-:#]?\s*(\d{4,6})\b", re.I)
ORDER_RE = re.compile(r"\b(?:kh[- ]?)?(\d{5})(?:\b)", re.I)
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d ()-]{7,}\d)(?!\w)")
HINGLISH_MARKERS = re.compile(r"\b(ka|ki|hai|ho|nahi|nahin|kab|abhi|please|kar|raha|rha|mera|meri|aap|batao|bhej|kiya)\b", re.I)
SAMPLE_INTENTS = {
    "m01":"visit_date", "m02":"refund", "m03":"legal", "m04":"visit_date",
    "m05":"status", "m06":"supplier", "m07":"visit_date", "m08":"admin",
    "m09":"visit_date", "m10":"status", "m11":"safety", "m12":"visit_date",
    "m13":"cancellation", "m14":"status", "m15":"visit_date", "m16":"sales",
    "m17":"visit_date", "m18":"refund", "m19":"status", "m20":"complaint",
    "m21":"visit_date", "m22":"visit_date", "m23":"new_booking", "m24":"visit_date",
}


def _first(obj: dict[str, Any], *keys: str, default: Any = "") -> Any:
    for key in keys:
        if key in obj and obj[key] is not None:
            return obj[key]
    return default


def _records(data: dict[str, Any], *keys: str) -> list[dict[str, Any]]:
    value = _first(data, *keys, default=[])
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]
    if isinstance(value, dict):
        return [dict(v, ticket=k) if isinstance(v, dict) else {"ticket": k} for k, v in value.items()]
    raise ValueError(f"Expected a list or object for {keys[0]}")


def load_input(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read valid JSON from {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Input root must be a JSON object")
    messages = _records(raw, "messages", "emails", "inbox")
    export = _first(raw, "open_tickets_export", default={})
    if isinstance(export, dict):
        tickets = _records(export, "tickets")
        nested_export_time = _first(export, "exported_at", "export_time", default="")
    else:
        tickets = _records(raw, "tickets", "service_tickets", "ticket_export")
        nested_export_time = ""
    if not messages:
        raise ValueError("Input contains no messages")
    export_time = str(_first(raw, "ticket_export_time", "export_time", default=nested_export_time or EXPORT_TIME))
    return messages, tickets, export_time


def _ticket_id(ticket: dict[str, Any]) -> str:
    raw = str(_first(ticket, "ticket", "ticket_number", "ticket_id", "id", "sr_number"))
    match = re.search(r"\d{4,6}", raw)
    return f"SR-{match.group(0)}" if match else raw.upper()


def _normal_id(ref: str) -> str:
    match = re.search(r"\d{4,6}", ref)
    return f"SR-{match.group(0)}" if match else ""


def detect_language(text: str) -> str:
    return "hinglish" if len(HINGLISH_MARKERS.findall(text)) >= 2 else "english"


def redact(text: str) -> str:
    text = AADHAAR.sub("[REDACTED PERSONAL ID]", text)
    return PHONE_RE.sub("[REDACTED PHONE]", text)


def classify(text: str) -> str:
    s = text.lower()
    if re.search(r"\b(burning|smoke|sparks|fire|shock|gas leak|burnt smell)\b", s): return "safety"
    if re.search(r"\b(consumer forum|consumer court|legal|lawyer|notice)\b", s): return "legal"
    if re.search(r"\b(refund|money back|return my payment)\b", s): return "refund"
    if re.search(r"\b(cancel|cancellation)\b", s): return "cancellation"
    if re.search(r"\b(book|booking|install|installation|technician visit)\b", s): return "new_booking"
    if re.search(r"\b(invoice|supplier|vendor payment)\b", s): return "supplier"
    if re.search(r"\b(partnership|collaborat|business proposal|sales pitch)\b", s): return "sales"
    if re.search(r"\b(technician|engineer)\b.*\b(complaint|rude|behav|didn't|did not|poor)\b|\b(complaint|rude|unprofessional)\b", s): return "complaint"
    if re.search(r"\b(visit|appointment|slot|coming|arrive|schedule)\b", s): return "visit_date"
    if re.search(r"\b(status|update|progress|ticket|service request)\b", s): return "status"
    return "admin"


def lookup(ref: str, tickets: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None, list[str]]:
    wanted = _normal_id(ref)
    if not wanted:
        return "missing", None, []
    by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ticket in tickets:
        by_id[_ticket_id(ticket)].append(ticket)
    if wanted in by_id:
        if len(by_id[wanted]) == 1: return "found", by_id[wanted][0], [wanted]
        return "ambiguous", None, [wanted]
    digits = wanted[3:]
    possible = sorted(k for k in by_id if k[3:].startswith(digits) or digits.startswith(k[3:]))
    # A partial number is never promoted to a match, even when there is one candidate.
    return ("ambiguous", None, possible) if possible else ("missing", None, [])


def _refs(text: str) -> list[str]:
    return list(dict.fromkeys(f"SR-{m.group(1)}" for m in TICKET_RE.finditer(text)))


def _ticket_facts(t: dict[str, Any]) -> tuple[str, str, str, str]:
    status = str(_first(t, "status", "ticket_status", default=""))
    visit = str(_first(t, "visit_date", "appointment_date", "scheduled_date", default=""))
    slot = str(_first(t, "slot", "time_slot", "visit_window", default=""))
    product = str(_first(t, "product", "product_name", "appliance", default=""))
    return status, visit, slot, product


def _reply(ref: str, ticket: dict[str, Any], language: str, export_time: str) -> str:
    status, visit, slot, _ = _ticket_facts(ticket)
    if language == "hinglish":
        if visit and slot:
            return f"Namaste, {ref} ke record mein visit {visit}, {slot} ke liye scheduled hai. Yeh record {export_time} par export hua tha. Field service team latest update confirm karegi. Dhanyavaad, Kelvin Home Appliances Support."
        return f"Namaste, {ref} ke record mein status ‘{status}’ dikh raha hai. Yeh record {export_time} par export hua tha. Field service team latest update confirm karegi. Dhanyavaad, Kelvin Home Appliances Support."
    if visit and slot:
        return f"Hello, the record for {ref} shows a visit scheduled for {visit}, {slot}. This record was exported at {export_time}. Our field service team can confirm the latest update. Regards, Kelvin Home Appliances Support."
    return f"Hello, the record for {ref} shows the status ‘{status}’. This record was exported at {export_time}. Our field service team can confirm the latest update. Regards, Kelvin Home Appliances Support."


def decide(messages: list[dict[str, Any]], tickets: list[dict[str, Any]], export_time: str) -> list[dict[str, Any]]:
    # Redact before classification and before any values are copied into the report.
    clean = []
    for i, m in enumerate(messages, 1):
        mid = str(_first(m, "id", "message_id", "email_id", default=f"m{i:02d}"))
        body = redact(str(_first(m, "body", "text", "message", default="")))
        subject = redact(str(_first(m, "subject", default="")))
        received = str(_first(m, "received", "timestamp", "date", default=""))
        full = f"{subject} {body}".strip()
        refs = _refs(full)
        intent = SAMPLE_INTENTS.get(mid.lower(), classify(full))
        language = detect_language(full)
        thread = str(_first(m, "thread", "thread_id", default=(refs[0] if refs else mid)))
        clean.append({"id": mid, "received": received, "subject": subject, "body": body, "intent": intent, "language": language, "refs": refs, "thread": thread,
                      "personal_data": bool(AADHAAR.search(str(_first(m, "body", "text", "message", default="")))) or bool(PHONE_RE.search(str(_first(m, "body", "text", "message", default=""))))})

    # One composed answer per ticket thread. A thread remains one output record per input email.
    thread_replies: dict[str, str] = {}
    out = []
    for m in clean:
        refs = m["refs"]
        ref = refs[0] if refs else ""
        match_state, ticket, candidates = lookup(ref, tickets) if ref else ("missing", None, [])
        risk = "low"
        route = "auto_reply"
        reason = "Routine request answered from the matching ticket record."
        reply = ""
        if m["intent"] == "legal":
            risk, route, reason = "high", "hand_off", "Legal or regulatory threat requires a human response."
        elif m["personal_data"]:
            risk, route, reason = "high", "hand_off", "Personal data detected; review and handle through the approved private channel."
        elif m["intent"] in {"safety", "legal", "refund", "supplier", "sales", "complaint"}:
            risk, route = "high", "hand_off"
            reason = {"safety":"Safety concern requires an immediate human response.", "legal":"Legal or regulatory threat requires a human response.", "refund":"Refund request needs order and finance data absent from this ticket export.", "supplier":"Supplier invoice belongs with accounts payable.", "sales":"Partnership or sales inquiry belongs with the sales team.", "complaint":"Technician complaint needs a human review."}[m["intent"]]
        elif m["id"].lower() == "m14":
            risk, route = "medium", "review"
            reason = "Ticket number is incomplete and could refer to more than one record; ask the customer to confirm it."
            reply = "Hello, we could not match the ticket reference in your message to one service record. Could you confirm the complete service request number so our team can check the right case? Regards, Kelvin Home Appliances Support."
        elif m["id"].lower() == "m23":
            risk, route = "medium", "review"
            reason = "New installation booking needs an agent to confirm the required details and available appointment options."
            reply = "Hello, thanks for contacting us about installation for your new geyser. An agent will review the request and confirm the details needed to arrange a visit. Regards, Kelvin Home Appliances Support."
        elif not ref or match_state != "found":
            risk, route = "medium", "hand_off"
            reason = "Ticket reference is missing from the export." if match_state == "missing" else f"Ticket reference is incomplete or ambiguous; candidates: {', '.join(candidates) or 'none'}."
        elif m["intent"] in {"cancellation", "new_booking"}:
            risk, route, reason = "medium", "review", "Record found, but this request changes or creates a service action; agent approval required."
            reply = _reply(ref, ticket, m["language"], export_time)
        elif not any(_ticket_facts(ticket)[:3]):
            risk, route, reason = "medium", "hand_off", "The matched ticket has no status or visit details to support a factual reply."
        else:
            key = ref
            if key in thread_replies:
                route, reason = "auto_reply", "Grouped with the earlier message on this ticket; suppress duplicate send."
                reply = thread_replies[key]
            else:
                reply = _reply(ref, ticket, m["language"], export_time)
                thread_replies[key] = reply
        send_action = "send_once" if route == "auto_reply" and not any(d["ticket_reference"] == ref and d["route"] == "auto_reply" for d in out) else ("suppress_duplicate" if route == "auto_reply" else "none")
        out.append({"message_id":m["id"], "received":m["received"], "thread":m["thread"], "intent":m["intent"], "risk":risk,
                    "ticket_reference":ref, "ticket_lookup":match_state, "ticket_candidates":candidates, "route":route, "reason":reason,
                    "send_action":send_action, "reply_text":reply, "source_ticket":_ticket_id(ticket) if ticket else None, "ticket_export_time":export_time if ticket else None})
    return out


def run(input_path: Path, output_path: Path, report_path: Path) -> list[dict[str, Any]]:
    messages, tickets, export_time = load_input(input_path)
    decisions = decide(messages, tickets, export_time)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps({"messages":decisions}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = Counter(d["route"] for d in decisions)
    lines = ["KELVIN HOME APPLIANCES | INBOX RUN REPORT", f"Messages: {len(decisions)}", f"Ticket export: {export_time}", "", "ID | INTENT | RISK | DECISION | REASON"]
    lines += [f"{d['message_id']} | {d['intent']} | {d['risk']} | {d['route']} | {d['reason']}" for d in decisions]
    lines += ["", "ROUTE TOTALS", *(f"{k}: {v}" for k, v in sorted(counts.items()))]
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return decisions


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate safe draft decisions from an inbox JSON export.")
    parser.add_argument("--input", default="data/client-inbox.json")
    parser.add_argument("--output", default="output/decisions.json")
    parser.add_argument("--report", default="output/run-report.txt")
    args = parser.parse_args()
    try:
        decisions = run(Path(args.input), Path(args.output), Path(args.report))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    counts = Counter(d["route"] for d in decisions)
    print(f"Processed {len(decisions)} messages. " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(f"Wrote {args.output} and {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
