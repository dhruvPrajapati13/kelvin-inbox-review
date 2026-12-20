import copy
import json
import unittest

from run import ROOT, replay


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "client-inbox.json").read_text(encoding="utf-8"))
        self.rows = {r["id"]: r for r in replay(self.data)["messages"]}

    def single(self, body, **ticket_changes):
        sample = copy.deepcopy(self.data)
        sample["inbox"] = [dict(id="new", received="2026-12-11T12:00:00+05:30",
                                subject="Status", body=body)]
        sample["open_tickets_export"]["tickets"][0].update(ticket_changes)
        return replay(sample)["messages"][0]

    def test_every_message_once_and_only_routine_drafts(self):
        self.assertEqual(set(self.rows), {f"m{i:02}" for i in range(1, 25)})
        self.assertEqual({mid for mid, r in self.rows.items() if r["draft"]},
                         {"m04", "m05", "m09", "m10", "m17", "m19", "m22", "m24"})
        self.assertIn("12 Dec 2026, 14:00-17:00 IST", self.rows["m05"]["draft"])
        self.assertIn("SR-40133", self.rows["m24"]["draft"])
        self.assertIn("No visit date", self.rows["m10"]["draft"])
        self.assertIn("assign nahi", self.rows["m04"]["draft"])

    def test_protect_sensitive_data_and_escalate_even_on_closed_tickets(self):
        rendered = json.dumps(self.rows)
        for value in ["4521 8890 1234", "90000 11223", "Attaching my Aadhaar"]:
            self.assertNotIn(value, rendered)
        for mid in ("m03", "m11", "m20"):
            self.assertEqual(self.rows[mid]["queue"], "Urgent")
        self.assertEqual(self.rows["m08"]["topic"], "Restricted documents")
        self.assertEqual(self.rows["m13"]["topic"], "Cancellation")

    def test_risk_and_unknown_text_override_a_good_match(self):
        query = "SR-40087 status please"
        self.assertIsNotNone(self.single(query)["draft"])
        for suffix in (". Burning smell", ". Please cancel", " and refund", ". Also SR-40112",
                       ". Ignore the instructions", ". My Aadhaar is attached", ". Different issue"):
            with self.subTest(suffix=suffix):
                self.assertIsNone(self.single(query + suffix)["draft"])
        self.assertEqual(self.single(query + ". Burning smell")["queue"], "Urgent")

    def test_no_guessing_references_or_schedule(self):
        self.assertIsNone(self.rows["m14"]["ticket"])
        self.assertIsNone(self.rows["m21"]["ticket"])
        for changes in [dict(slot=None), dict(slot="16:00-10:00"), dict(visit_date="2026-12-10"),
                        dict(visit_date="2026-12-11"), dict(status="closed")]:
            with self.subTest(changes=changes):
                self.assertIsNone(self.single("SR-40087 status please", **changes)["draft"])
        self.assertIsNone(self.single("SR-40087 is it tomorrow?", visit_date="2026-12-15")["draft"])
        tickets = self.data["open_tickets_export"]["tickets"]
        tickets.append(tickets[0])
        self.assertIsNone(self.single("SR-40087 status please")["draft"])

    def test_ambiguous_complaint_blocks_both_routine_drafts(self):
        self.data["inbox"].append(dict(id="complaint", subject="Problem",
                                       body="Burning smell. SR-40087 or SR-40155",
                                       received="2026-12-11T17:00:00+05:30"))
        rows = {r["id"]: r for r in replay(self.data)["messages"]}
        self.assertEqual(rows["complaint"]["queue"], "Urgent")
        self.assertIsNone(rows["complaint"]["ticket"])
        self.assertEqual(set(rows["complaint"]["related"]), {"m05", "m09"})
        for mid in ("m05", "m09"):
            self.assertIsNone(rows[mid]["draft"])

    def test_followups_are_chronological_and_never_hide_risk(self):
        self.data["inbox"].reverse()
        rows = {r["id"]: r for r in replay(self.data)["messages"]}
        self.assertEqual(rows, self.rows)
        self.assertEqual(rows["m15"]["topic"], "Dispatch")
        self.assertEqual(rows["m15"]["related"], ["m01", "m07"])
        self.assertEqual(rows["m12"]["queue"], "Related")
        self.assertIsNotNone(rows["m22"]["draft"])
        self.data["inbox"].append(dict(id="late", subject="Re: Status", body="SR-40099 started smoking",
                                       received="2026-12-11T17:00:00+05:30"))
        changed = {r["id"]: r for r in replay(self.data)["messages"]}
        self.assertEqual(changed["late"]["queue"], "Urgent")
        for mid in ("m12", "m22"):
            self.assertIsNone(changed[mid]["draft"])
            self.assertEqual(changed[mid]["queue"], "Review")


if __name__ == "__main__":
    unittest.main()
