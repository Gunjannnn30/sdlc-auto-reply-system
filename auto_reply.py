#!/usr/bin/env python3
"""Deterministic, fail-safe auto-reply triage engine for Kelvin Home Appliances."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_EXPORT_TIME = "2026-12-11T07:00:00+05:30"
MAX_REPLY_LENGTH = 500

# Personal-data patterns (redacted before classification, logging, or draft validation).
AADHAAR_RE = re.compile(r"(?<![\d+])(?:\d[ -]?){11}\d(?!\d)")
# Matches phone numbers with at least 10 digits (ignoring ISO dates like 2026-12-11).
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d(?:[ ()-]*\d){9,14})(?!\w)")

# Identifier & entity extraction patterns.
TICKET_RE = re.compile(r"\b(?:sr|ticket)\s*[-:#]?\s*(\d{4,6})\b", re.I)
ORDER_RE = re.compile(r"\bKH[- ]?(\d{5})\b", re.I)
MODEL_RE = re.compile(r"\bKMW[- ]?\d{2,4}\b", re.I)
PRODUCT_RE = re.compile(
    r"\b("
    r"split ac|window ac|ac|air conditioner|mixer grinder|washing machine|washer|"
    r"fridge|refrigerator|chimney|microwave|water purifier|dishwasher|geyser|air fryer"
    r")\b",
    re.I,
)

# Language detection markers for Roman-script Hindi + English (Hinglish).
HINGLISH_MARKERS = re.compile(
    r"\b(ka|ki|ke|hai|hain|ho|hoga|nahi|nahin|kab|abhi|kal|mera|meri|aap|aayega|"
    r"batao|bhej|kiya|kar|raha|rahe|rha|bhaiya|namaste|dhanyavaad|mein|par|se|kisi|aur|liye|karein)\b",
    re.I,
)

# Time-window normalization (e.g. "10:00 to 13:00" or "10:00 - 13:00" -> "10:00-13:00").
SLOT_RE = re.compile(r"^\s*(\d{1,2}:\d{2})\s*(?:-|–|—|to)\s*(\d{1,2}:\d{2})\s*$", re.I)

# Phrases that must never appear in an outbound draft (promises, liability, safety claims).
FORBIDDEN_DRAFT_PATTERNS = (
    re.compile(r"\b(safe to use|completely safe|you can keep using)\b", re.I),
    re.compile(r"\b(we promise|guaranteed?|refund approved|money refunded|we will refund)\b", re.I),
    re.compile(r"\b(compensation|discount|we admit|our fault|cancelled successfully|has been cancelled)\b", re.I),
    re.compile(r"\b(refund will arrive|refund within|estimated refund)\b", re.I),
)


def _first(obj: dict[str, Any], *keys: str, default: Any = "") -> Any:
    for key in keys:
        if key in obj and obj[key] is not None:
            return obj[key]
    return default


def _records(data: dict[str, Any], *keys: str) -> list[dict[str, Any]]:
    value = _first(data, *keys, default=[])
    if isinstance(value, list):
        records: list[dict[str, Any]] = []
        for idx, item in enumerate(value):
            if not isinstance(item, dict):
                raise ValueError(f"Malformed record at {keys[0]}[{idx}]: expected a JSON object")
            records.append(item)
        return records
    if isinstance(value, dict):
        records = []
        for key, item in value.items():
            if not isinstance(item, dict):
                raise ValueError(f"Malformed record at {keys[0]}.{key}: expected a JSON object")
            records.append(dict(item, ticket=key))
        return records
    raise ValueError(f"Expected a list or object for {keys[0]}")


def normalize_timestamp(value: str) -> str:
    """Normalize ISO-8601 timestamps to IST (+05:30) deterministically."""
    text = str(value).strip()
    if not text:
        return ""
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError:
        return text
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(IST).isoformat(timespec="seconds")


def load_input(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Load inbox messages, ticket export rows, and export timestamp; fail loudly on bad shape."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read valid JSON from {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Input root must be a JSON object")
    messages = _records(raw, "messages", "emails", "inbox")
    export = _first(raw, "open_tickets_export", default=None)
    if export is not None:
        if not isinstance(export, dict):
            raise ValueError("Expected open_tickets_export to be a JSON object")
        tickets = _records(export, "tickets")
        nested_export_time = _first(export, "exported_at", "export_time", default="")
    else:
        tickets = _records(raw, "tickets", "service_tickets", "ticket_export")
        nested_export_time = ""
    if not messages:
        raise ValueError("Input contains no messages")
    export_time = normalize_timestamp(
        str(_first(raw, "ticket_export_time", "export_time", default=nested_export_time or DEFAULT_EXPORT_TIME))
    )
    return messages, tickets, export_time


def _ticket_id(ticket: dict[str, Any]) -> str:
    raw = str(_first(ticket, "ticket", "ticket_number", "ticket_id", "id", "sr_number"))
    match = re.search(r"\d{4,6}", raw)
    return f"SR-{match.group(0)}" if match else raw.upper()


def _normal_id(ref: str) -> str:
    match = re.search(r"\d{4,6}", ref)
    return f"SR-{match.group(0)}" if match else ""


def format_slot(slot: str) -> str:
    """Format time windows consistently across every reply (e.g. '10:00-13:00')."""
    text = slot.strip()
    match = SLOT_RE.match(text)
    if not match:
        return text
    return f"{match.group(1)}-{match.group(2)}"


def detect_language(text: str) -> str:
    """Detect Hinglish vs English before selecting a reply template."""
    return "hinglish" if len(HINGLISH_MARKERS.findall(text)) >= 2 else "english"


def find_personal_data_flags(text: str) -> list[str]:
    """Return PII category labels present in text without returning any raw values."""
    flags: list[str] = []
    if AADHAAR_RE.search(text):
        flags.append("aadhaar")
    without_aadhaar = AADHAAR_RE.sub(" ", text)
    if PHONE_RE.search(without_aadhaar):
        flags.append("phone")
    return flags


def redact(text: str) -> str:
    """Replace Aadhaar-like IDs and phone numbers before classification or logging."""
    text = AADHAAR_RE.sub("[REDACTED PERSONAL ID]", text)
    return PHONE_RE.sub("[REDACTED PHONE]", text)


def extract_ticket_refs(text: str) -> list[str]:
    return list(dict.fromkeys(f"SR-{m.group(1)}" for m in TICKET_RE.finditer(text)))


def extract_order_refs(text: str) -> list[str]:
    return list(dict.fromkeys(f"KH-{m.group(1)}" for m in ORDER_RE.finditer(text)))


def extract_products(text: str) -> list[str]:
    found: list[str] = []
    for match in MODEL_RE.finditer(text):
        found.append(match.group(0).upper().replace(" ", "-"))
    for match in PRODUCT_RE.finditer(text):
        value = " ".join(match.group(1).lower().split())
        if value == "ac":
            value = "AC"
        found.append(value)
    return list(dict.fromkeys(found))


def classify(text: str, has_ticket_ref: bool = False) -> str:
    """Deterministic, priority-ordered intent classifier (highest risk first)."""
    s = text.lower()
    if re.search(r"\b(burning|smoke|sparks|fire|shock|gas leak|burnt smell)\b", s):
        return "safety"
    if re.search(r"\b(consumer forum|consumer court|legal|lawyer|legal notice)\b", s):
        return "legal"
    if re.search(r"\b(refund|money back|return my payment)\b", s):
        return "refund"
    if re.search(r"\b(cancel|cancellation)\b", s):
        return "cancellation"
    if re.search(r"\b(aadhaar|aadhar|pan card|kyc|passport|warranty claim documents)\b", s):
        return "admin"
    if re.search(r"\b(invoice|supplier|vendor payment|overdue by \d+ days)\b", s):
        return "supplier"
    if re.search(r"\b(partnership|collaborat|business proposal|sales pitch|cut your ticket volume)\b", s):
        return "sales"
    if re.search(
        r"\b(technician|engineer)\b.*\b(complaint|rude|behav\w*|didn't|did not|poor|extra in cash)\b"
        r"|\b(complaint|rude|unprofessional|wrong technician)\b",
        s,
    ):
        return "complaint"
    if re.search(r"\b(new booking|book installation|want to book|install|installation)\b", s) or (
        not has_ticket_ref and re.search(r"\b(book|booking)\b", s)
    ):
        return "new_booking"
    if re.search(
        r"\b(visit|appointment|slot|coming|arrive|schedule|scheduled|service date|confirm the date|"
        r"when (?:he|it|will|is)|where is my technician|kab aayega|kab hoga|tomorrow|day off|nobody)\b",
        s,
    ):
        return "visit_date"
    if re.search(r"\b(status|update|progress|ticket|service request)\b", s):
        return "status"
    return "admin"


def lookup(ref: str, tickets: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None, list[str]]:
    """Match a normalized SR ticket ID against the export without ever guessing partial matches."""
    wanted = _normal_id(ref)
    if not wanted:
        return "missing", None, []
    by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ticket in tickets:
        by_id[_ticket_id(ticket)].append(ticket)
    if wanted in by_id:
        if len(by_id[wanted]) == 1:
            return "found", by_id[wanted][0], [wanted]
        return "ambiguous", None, [wanted]
    digits = wanted[3:]
    possible = sorted(k for k in by_id if k[3:].startswith(digits) or digits.startswith(k[3:]))
    # A partial number is never promoted to a match, even if only one candidate exists.
    return ("ambiguous", None, possible) if possible else ("missing", None, [])


def _ticket_facts(ticket: dict[str, Any]) -> tuple[str, str, str, str]:
    status = str(_first(ticket, "status", "ticket_status", default=""))
    visit = str(_first(ticket, "visit_date", "appointment_date", "scheduled_date", default=""))
    slot = format_slot(str(_first(ticket, "slot", "time_slot", "visit_window", default="")))
    product = str(_first(ticket, "product", "product_name", "appliance", default=""))
    return status, visit, slot, product


def _compose_routine_reply(ref: str, ticket: dict[str, Any], language: str, export_time: str) -> str:
    status, visit, slot, _ = _ticket_facts(ticket)
    if language == "hinglish":
        if visit and slot:
            return (
                f"Namaste, {ref} ke record mein visit {visit}, {slot} ke liye scheduled hai. "
                f"Yeh record {export_time} par export hua tha. "
                f"Field service team latest update confirm karegi. "
                f"Kisi aur help ke liye is email ka reply karein. "
                f"Dhanyavaad, Kelvin Home Appliances Support."
            )
        return (
            f"Namaste, {ref} ke record mein status ‘{status}’ dikh raha hai. "
            f"Yeh record {export_time} par export hua tha. "
            f"Field service team latest update confirm karegi. "
            f"Kisi aur help ke liye is email ka reply karein. "
            f"Dhanyavaad, Kelvin Home Appliances Support."
        )
    if visit and slot:
        return (
            f"Hello, the record for {ref} shows a visit scheduled for {visit}, {slot}. "
            f"This record was exported at {export_time}. "
            f"Our field service team can confirm the latest update. "
            f"Reply to this email if you need any further help. "
            f"Regards, Kelvin Home Appliances Support."
        )
    return (
        f"Hello, the record for {ref} shows the status ‘{status}’. "
        f"This record was exported at {export_time}. "
        f"Our field service team can confirm the latest update. "
        f"Reply to this email if you need any further help. "
        f"Regards, Kelvin Home Appliances Support."
    )


def _compose_cancellation_draft(ref: str, ticket: dict[str, Any], language: str, export_time: str) -> str:
    status, visit, slot, _ = _ticket_facts(ticket)
    if language == "hinglish":
        detail = f"visit {visit}, {slot} ke liye scheduled hai" if visit and slot else f"status ‘{status}’ hai"
        return (
            f"Namaste, {ref} ke record mein abhi {detail} (export: {export_time}). "
            f"Abhi cancellation process nahi hua hai; hamari team aapka request review karke update karegi. "
            f"Kisi aur help ke liye is email ka reply karein. "
            f"Dhanyavaad, Kelvin Home Appliances Support."
        )
    detail = f"a visit scheduled for {visit}, {slot}" if visit and slot else f"the status ‘{status}’"
    return (
        f"Hello, the record for {ref} currently shows {detail} (exported at {export_time}). "
        f"Your cancellation has not been processed yet; our team will review the request and confirm the next step. "
        f"Reply to this email if you need any further help. "
        f"Regards, Kelvin Home Appliances Support."
    )


def _compose_booking_draft(products: list[str], language: str) -> str:
    product_text = f" for your new {products[0]}" if products else ""
    if language == "hinglish":
        item = f" aapke naye {products[0]} ke" if products else ""
        return (
            f"Namaste,{item} installation request ke liye contact karne ka dhanyavaad. "
            f"Ek agent request review karega aur visit arrange karne ke liye zaroori details confirm karega. "
            f"Kisi aur help ke liye is email ka reply karein. "
            f"Dhanyavaad, Kelvin Home Appliances Support."
        )
    return (
        f"Hello, thanks for contacting us about installation{product_text}. "
        f"An agent will review the request and confirm the details needed to arrange a visit. "
        f"Reply to this email if you have preferred dates or details to share. "
        f"Regards, Kelvin Home Appliances Support."
    )


def _compose_ambiguous_ticket_draft(language: str) -> str:
    if language == "hinglish":
        return (
            "Namaste, hum aapke message ka ticket reference ek service record se match nahi kar sake. "
            "Kripya is email ka reply karke poora service request number confirm karein taaki hamari team sahi case check kar sake. "
            "Dhanyavaad, Kelvin Home Appliances Support."
        )
    return (
        "Hello, we could not match the ticket reference in your message to one service record. "
        "Please reply to this email with the complete service request number so our team can check the right case. "
        "Regards, Kelvin Home Appliances Support."
    )


def validate_draft(
    draft: str,
    *,
    allowed_refs: set[str],
    expected_language: str,
    export_time: str = "",
    requires_export_time: bool = False,
) -> tuple[bool, list[str]]:
    """Validate a composed draft before it can be marked auto_reply or review."""
    if not draft:
        return True, []
    issues: list[str] = []
    if len(draft) > MAX_REPLY_LENGTH:
        issues.append(f"draft exceeds {MAX_REPLY_LENGTH} characters")
    if AADHAAR_RE.search(draft) or PHONE_RE.search(draft):
        issues.append("draft contains potential personal data")
    for pattern in FORBIDDEN_DRAFT_PATTERNS:
        if pattern.search(draft):
            issues.append(f"draft contains disallowed phrase ({pattern.pattern})")
    draft_refs = set(extract_ticket_refs(draft)) | set(extract_order_refs(draft))
    unexpected = sorted(draft_refs - allowed_refs)
    if unexpected:
        issues.append(f"draft introduces ungrounded reference(s): {', '.join(unexpected)}")
    if requires_export_time and export_time and export_time not in draft:
        issues.append("draft quotes a ticket record without its export timestamp")
    actual_lang = detect_language(draft)
    if expected_language == "hinglish" and actual_lang != "hinglish":
        issues.append("draft language does not match detected Hinglish message")
    return (not issues), issues


def decide(messages: list[dict[str, Any]], tickets: list[dict[str, Any]], export_time: str) -> list[dict[str, Any]]:
    """Run the full deterministic pipeline: redact -> normalize -> extract -> classify -> lookup -> guardrails -> validate -> route."""
    norm_export_time = normalize_timestamp(export_time)
    clean: list[dict[str, Any]] = []
    for idx, message in enumerate(messages, 1):
        mid = str(_first(message, "id", "message_id", "email_id", default=f"m{idx:02d}"))
        raw_sender = str(_first(message, "sender", "from", "sender_email", default=""))
        raw_subject = str(_first(message, "subject", default=""))
        raw_body = str(_first(message, "body", "text", "message", default=""))
        raw_combined = f"{raw_sender} {raw_subject} {raw_body}".strip()
        personal_data_flags = find_personal_data_flags(raw_combined)

        # Redact immediately before extraction, classification, logging, or output generation.
        sender = redact(raw_sender).strip()
        subject = redact(raw_subject)
        body = redact(raw_body)
        received = normalize_timestamp(str(_first(message, "received", "timestamp", "date", default="")))
        full = f"{subject} {body}".strip()

        ticket_refs = extract_ticket_refs(full)
        order_refs = extract_order_refs(full)
        products = extract_products(full)
        intent = classify(full, has_ticket_ref=bool(ticket_refs))
        language = detect_language(full)
        thread = str(_first(message, "thread", "thread_id", default=(ticket_refs[0] if ticket_refs else mid)))

        clean.append(
            {
                "id": mid,
                "sender": sender,
                "received": received,
                "subject": subject,
                "body": body,
                "intent": intent,
                "language": language,
                "ticket_refs": ticket_refs,
                "order_refs": order_refs,
                "products": products,
                "thread": thread,
                "personal_data_flags": personal_data_flags,
            }
        )

    thread_replies: dict[str, str] = {}
    decisions: list[dict[str, Any]] = []

    for m in clean:
        refs = m["ticket_refs"]
        ref = refs[0] if refs else ""
        match_state, ticket, candidates = lookup(ref, tickets) if ref else ("missing", None, [])
        risk = "low"
        route = "auto_reply"
        reason = "Routine request answered from the matching ticket record."
        reply = ""
        requires_export_time = False

        # Hard guardrails first: safety, legal, PII, money, third parties, complaints.
        if m["intent"] == "legal":
            risk, route, reason = "high", "hand_off", "Legal or regulatory threat requires a human response."
        elif m["personal_data_flags"]:
            risk, route = "high", "hand_off"
            reason = (
                f"Personal data detected ({', '.join(m['personal_data_flags'])}); "
                "review and handle through the approved private channel."
            )
        elif m["intent"] in {"safety", "refund", "supplier", "sales", "complaint"}:
            risk, route = "high", "hand_off"
            reason = {
                "safety": "Safety concern requires an immediate human response.",
                "refund": "Refund request needs order and finance data absent from this ticket export.",
                "supplier": "Supplier invoice belongs with accounts payable.",
                "sales": "Partnership or sales inquiry belongs with the sales team.",
                "complaint": "Technician complaint needs a human review.",
            }[m["intent"]]
        elif match_state == "ambiguous":
            risk, route = "medium", "review"
            reason = (
                "Ticket number is incomplete and could refer to more than one record; "
                "ask the customer to confirm it."
            )
            reply = _compose_ambiguous_ticket_draft(m["language"])
        elif m["intent"] == "new_booking" and not ref:
            risk, route = "medium", "review"
            reason = (
                "New installation booking needs an agent to confirm the required details "
                "and available appointment options."
            )
            reply = _compose_booking_draft(m["products"], m["language"])
        elif not ref or match_state != "found":
            risk, route = "medium", "hand_off"
            reason = (
                "Ticket reference is missing from the export."
                if match_state == "missing"
                else f"Ticket reference is incomplete or ambiguous; candidates: {', '.join(candidates) or 'none'}."
            )
        elif m["intent"] in {"cancellation", "new_booking"}:
            risk, route = "medium", "review"
            reason = "Record found, but this request changes or creates a service action; agent approval required."
            requires_export_time = True
            if m["intent"] == "cancellation":
                reply = _compose_cancellation_draft(ref, ticket, m["language"], norm_export_time)
            else:
                reply = _compose_booking_draft(m["products"], m["language"])
                requires_export_time = False
        elif not any(_ticket_facts(ticket)[:3]):
            risk, route = "medium", "hand_off"
            reason = "The matched ticket has no status or visit details to support a factual reply."
        else:
            requires_export_time = True
            if ref in thread_replies:
                route = "auto_reply"
                reason = "Grouped with the earlier message on this ticket; suppress duplicate send."
                reply = thread_replies[ref]
            else:
                reply = _compose_routine_reply(ref, ticket, m["language"], norm_export_time)
                thread_replies[ref] = reply

        # Validate every generated draft against the record and safety rules. Fail safe to hand_off.
        allowed_refs = {ref} if ticket else set()
        validation_ok, validation_issues = validate_draft(
            reply,
            allowed_refs=allowed_refs,
            expected_language=m["language"],
            export_time=norm_export_time,
            requires_export_time=requires_export_time,
        )
        if not validation_ok:
            risk = "high"
            route = "hand_off"
            reason = f"Draft failed safety validation ({'; '.join(validation_issues)}); handed to a person."
            reply = ""

        # Suppress duplicate sends when an earlier message on the same ticket already queues a send.
        if route == "auto_reply":
            already_sent = any(d["ticket_reference"] == ref and d["route"] == "auto_reply" for d in decisions)
            send_action = "suppress_duplicate" if already_sent else "send_once"
        else:
            send_action = "none"

        decisions.append(
            {
                "message_id": m["id"],
                "sender": m["sender"],
                "received": m["received"],
                "thread": m["thread"],
                "language": m["language"],
                "intent": m["intent"],
                "risk": risk,
                "ticket_reference": ref,
                "order_references": m["order_refs"],
                "products": m["products"],
                "personal_data_flags": m["personal_data_flags"],
                "ticket_lookup": match_state,
                "ticket_candidates": candidates,
                "route": route,
                "reason": reason,
                "send_action": send_action,
                "validation": "passed" if validation_ok else "failed",
                "reply_text": reply,
                "source_ticket": _ticket_id(ticket) if ticket else None,
                "ticket_export_time": norm_export_time if ticket else None,
            }
        )
    return decisions


def build_summary(decisions: list[dict[str, Any]], export_time: str) -> dict[str, Any]:
    """Build deterministic aggregate metrics from decision rows."""
    route_counts = dict(sorted(Counter(d["route"] for d in decisions).items()))
    intent_counts = dict(sorted(Counter(d["intent"] for d in decisions).items()))
    language_counts = dict(sorted(Counter(d["language"] for d in decisions).items()))
    risk_counts = dict(sorted(Counter(d["risk"] for d in decisions).items()))
    return {
        "total_messages": len(decisions),
        "ticket_export_time": export_time,
        "route_counts": route_counts,
        "intent_counts": intent_counts,
        "language_counts": language_counts,
        "risk_counts": risk_counts,
        "unique_auto_sends": sum(1 for d in decisions if d["send_action"] == "send_once"),
        "suppressed_duplicates": sum(1 for d in decisions if d["send_action"] == "suppress_duplicate"),
        "pii_redacted_messages": sum(1 for d in decisions if d["personal_data_flags"]),
        "validation_passed": sum(1 for d in decisions if d["validation"] == "passed"),
        "validation_failed": sum(1 for d in decisions if d["validation"] == "failed"),
    }


def run(input_path: Path, output_path: Path, report_path: Path) -> list[dict[str, Any]]:
    messages, tickets, export_time = load_input(input_path)
    decisions = decide(messages, tickets, export_time)
    summary = build_summary(decisions, export_time)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps({"summary": summary, "messages": decisions}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    counts = Counter(d["route"] for d in decisions)
    lines = [
        "KELVIN HOME APPLIANCES | INBOX RUN REPORT",
        f"Messages: {len(decisions)}",
        f"Ticket export: {export_time}",
        f"Unique auto-sends: {summary['unique_auto_sends']} (suppressed duplicates: {summary['suppressed_duplicates']})",
        f"PII redacted messages: {summary['pii_redacted_messages']}",
        "",
        "ID | INTENT | RISK | DECISION | REASON",
    ]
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
