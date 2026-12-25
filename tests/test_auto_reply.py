import json
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import auto_reply

SAMPLE_INBOX_PATH = Path(__file__).resolve().parent.parent / "data" / "client-inbox.json"


class SafetyAndLookupTests(unittest.TestCase):
    def setUp(self):
        self.tickets = [
            {"ticket": "SR-40112", "status": "scheduled", "visit_date": "2026-12-11", "slot": "10:00 to 13:00"},
            {"ticket": "SR-40118", "status": "awaiting_part"},
            {"ticket": "SR-40133", "status": "closed"},
        ]

    def test_ticket_normalisation_is_exact_and_partial_is_ambiguous(self):
        self.assertEqual(auto_reply.lookup("sr 40133", self.tickets)[0], "found")
        state, ticket, candidates = auto_reply.lookup("SR-4011", self.tickets)
        self.assertEqual(state, "ambiguous")
        self.assertIsNone(ticket)
        self.assertEqual(candidates, ["SR-40112", "SR-40118"])

    def test_missing_ticket_is_not_an_error_or_a_guess(self):
        state, ticket, candidates = auto_reply.lookup("SR-40160", self.tickets)
        self.assertEqual((state, ticket, candidates), ("missing", None, []))

    def test_order_and_product_extraction_ignores_ticket_numbers(self):
        self.assertEqual(auto_reply.extract_order_refs("Refund for KH-77821 and SR-40112"), ["KH-77821"])
        self.assertEqual(
            auto_reply.extract_products("Burning smell from microwave model KMW-25"),
            ["KMW-25", "microwave"],
        )

    def test_timestamp_normalization_to_ist(self):
        self.assertEqual(auto_reply.normalize_timestamp("2026-12-11T01:30:00Z"), "2026-12-11T07:00:00+05:30")
        self.assertEqual(auto_reply.normalize_timestamp("2026-12-11T07:00:00+05:30"), "2026-12-11T07:00:00+05:30")
        self.assertEqual(auto_reply.normalize_timestamp("2026-12-11T07:00:00"), "2026-12-11T07:00:00+05:30")

    def test_sender_field_exists_and_stays_empty_when_missing(self):
        decisions = auto_reply.decide([{"id": "m01", "body": "Status of SR-40112?"}], self.tickets, "2026-12-11T07:00:00+05:30")
        self.assertIn("sender", decisions[0])
        self.assertEqual(decisions[0]["sender"], "")

    def test_reply_signoff_includes_way_to_reply(self):
        msgs = [
            {"id": "m01", "body": "Status of SR-40112?"},
            {"id": "m24", "body": "Mera ticket sr 40133 kab hoga please batao"},
        ]
        decisions = auto_reply.decide(msgs, self.tickets, "2026-12-11T07:00:00+05:30")
        self.assertIn("reply", decisions[0]["reply_text"].lower())
        self.assertIn("reply karein", decisions[1]["reply_text"].lower())

    def test_personal_data_is_redacted_before_decisions_are_written(self):
        messages = [
            {
                "id": "m08",
                "subject": "My request",
                "body": "Aadhaar 2345 6789 0123. Call me at +91 98765 43210 about SR-40112.",
            }
        ]
        result = auto_reply.decide(messages, self.tickets, "2026-12-11T07:00:00+05:30")
        rendered = json.dumps(result)
        self.assertNotIn("2345 6789 0123", rendered)
        self.assertNotIn("98765 43210", rendered)
        self.assertEqual(result[0]["route"], "hand_off")
        self.assertEqual(result[0]["personal_data_flags"], ["aadhaar", "phone"])

    def test_language_detection(self):
        self.assertEqual(auto_reply.detect_language("Mera ticket ka status kya hai, please batao"), "hinglish")
        self.assertEqual(auto_reply.detect_language("Can you share the current ticket status?"), "english")

    def test_time_window_formatting_is_consistent(self):
        self.assertEqual(auto_reply.format_slot("10:00 to 13:00"), "10:00-13:00")
        self.assertEqual(auto_reply.format_slot("10:00 - 13:00"), "10:00-13:00")
        self.assertEqual(auto_reply.format_slot("10:00-13:00"), "10:00-13:00")

    def test_safety_and_refund_never_auto_reply(self):
        msgs = [
            {"id": "m11", "body": "There is a burning smell from my microwave, ticket SR-40112"},
            {"id": "m02", "body": "Please issue a refund for order KH-77821"},
        ]
        decisions = auto_reply.decide(msgs, self.tickets, "2026-12-11T07:00:00+05:30")
        self.assertEqual([d["route"] for d in decisions], ["hand_off", "hand_off"])
        self.assertEqual([d["intent"] for d in decisions], ["safety", "refund"])

    def test_same_ticket_follow_up_does_not_create_a_second_send(self):
        msgs = [
            {"id": "m01", "body": "Any update on SR-40112?"},
            {"id": "m07", "body": "No one called about SR-40112"},
        ]
        decisions = auto_reply.decide(msgs, self.tickets, "2026-12-11T07:00:00+05:30")
        self.assertEqual(decisions[0]["route"], "auto_reply")
        self.assertEqual(decisions[1]["route"], "auto_reply")
        self.assertEqual(decisions[1]["send_action"], "suppress_duplicate")
        self.assertEqual(decisions[0]["reply_text"], decisions[1]["reply_text"])

    def test_ambiguous_ticket_routes_to_review_without_guessing(self):
        msgs = [{"id": "m14", "subject": "Status update needed", "body": "SR-4011 status please, booked on Monday."}]
        decisions = auto_reply.decide(msgs, self.tickets, "2026-12-11T07:00:00+05:30")
        self.assertEqual(decisions[0]["route"], "review")
        self.assertEqual(decisions[0]["ticket_lookup"], "ambiguous")
        self.assertEqual(decisions[0]["ticket_candidates"], ["SR-40112", "SR-40118"])
        self.assertNotIn("SR-40112", decisions[0]["reply_text"])
        self.assertNotIn("SR-40118", decisions[0]["reply_text"])

    def test_validator_rejects_ungrounded_ref_and_promises(self):
        ok, issues = auto_reply.validate_draft(
            "Hello, SR-99999 refund approved and safe to use.",
            allowed_refs={"SR-40112"},
            expected_language="english",
            export_time="2026-12-11T07:00:00+05:30",
            requires_export_time=True,
        )
        self.assertFalse(ok)
        self.assertGreaterEqual(len(issues), 3)

    def test_loader_fails_loudly_on_malformed_record(self):
        payload = {"messages": ["not-an-object"], "tickets": self.tickets}
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "bad.json"
            source.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaises(ValueError):
                auto_reply.load_input(source)

    def test_one_command_outputs_are_byte_deterministic_and_include_summary(self):
        payload = {
            "ticket_export_time": "2026-12-11T07:00:00+05:30",
            "messages": [{"id": "m01", "body": "Status of SR-40112?"}],
            "tickets": self.tickets,
        }
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / "inbox.json"
            source.write_text(json.dumps(payload), encoding="utf-8")
            auto_reply.run(source, root / "a.json", root / "a.txt")
            auto_reply.run(source, root / "b.json", root / "b.txt")
            self.assertEqual((root / "a.json").read_bytes(), (root / "b.json").read_bytes())
            self.assertEqual((root / "a.txt").read_bytes(), (root / "b.txt").read_bytes())
            parsed = json.loads((root / "a.json").read_text(encoding="utf-8"))
            self.assertEqual(parsed["summary"]["total_messages"], 1)
            self.assertEqual(parsed["summary"]["unique_auto_sends"], 1)


@unittest.skipUnless(SAMPLE_INBOX_PATH.exists(), "data/client-inbox.json is gitignored and not present in checkout")
class SampleInboxIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.messages, self.tickets, self.export_time = auto_reply.load_input(SAMPLE_INBOX_PATH)
        self.decisions = auto_reply.decide(self.messages, self.tickets, self.export_time)
        self.by_id = {d["message_id"]: d for d in self.decisions}

    def test_24_unique_decisions_and_exact_route_split(self):
        self.assertEqual(len(self.decisions), 24)
        self.assertEqual(len(self.by_id), 24)
        counts = Counter(d["route"] for d in self.decisions)
        self.assertEqual(counts, Counter({"auto_reply": 12, "review": 3, "hand_off": 9}))
        self.assertTrue(all(d["validation"] == "passed" for d in self.decisions))
        self.assertTrue(all("sender" in d and d["sender"] == "" for d in self.decisions))

    def test_sr40112_thread_produces_one_answer(self):
        thread_rows = [self.by_id["m01"], self.by_id["m07"], self.by_id["m15"]]
        self.assertEqual({r["thread"] for r in thread_rows}, {"SR-40112"})
        self.assertEqual([r["send_action"] for r in thread_rows], ["send_once", "suppress_duplicate", "suppress_duplicate"])
        self.assertEqual(len({r["reply_text"] for r in thread_rows}), 1)

    def test_hinglish_messages_and_redaction(self):
        self.assertEqual(self.by_id["m04"]["language"], "hinglish")
        self.assertEqual(self.by_id["m24"]["language"], "hinglish")
        self.assertEqual(self.by_id["m05"]["language"], "english")
        rendered = json.dumps(self.decisions)
        self.assertIsNone(auto_reply.AADHAAR_RE.search(rendered))
        self.assertIsNone(auto_reply.PHONE_RE.search(rendered))
        self.assertEqual(self.by_id["m08"]["personal_data_flags"], ["aadhaar"])
        self.assertEqual(self.by_id["m03"]["personal_data_flags"], ["phone"])

    def test_every_reply_uses_only_known_numbers(self):
        tickets_by_id = {auto_reply._ticket_id(t): t for t in self.tickets}
        for d in self.decisions:
            reply = d["reply_text"]
            if not reply:
                continue
            allowed = set(re.findall(r"\d+", self.export_time))
            if d["source_ticket"]:
                allowed |= set(re.findall(r"\d+", json.dumps(tickets_by_id[d["source_ticket"]])))
            reply_nums = set(re.findall(r"\d+", reply))
            self.assertTrue(reply_nums.issubset(allowed), f"{d['message_id']} has ungrounded numbers: {reply_nums - allowed}")


if __name__ == "__main__":
    unittest.main()
