"""Distinguish the observed paired results from the subsequent diagnosis."""
import unittest
from gate.reviewer import load
from study.confirmed import F, audit, read_csv
from study.confirm import SELECTION, ux_rows
from study.verify import E


class ConfirmationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.stats = audit()

    def test_counts_and_held_out_misses(self):
        self.assertEqual(self.stats["all"]["A"]["FN"], 6)
        self.assertEqual(self.stats["all"]["B"]["FN"], 2)
        self.assertEqual(self.stats["all"]["B"]["FP"], 0)
        self.assertEqual(self.stats["dev"]["B"]["TP"], 4)
        self.assertEqual(self.stats["reserved"]["B"]["TP"], 0)
        self.assertEqual({r["id"] for r in self.rows if r["expected"] != r["B"]}, {"F10", "F11"})

    def test_declared_provenance(self):
        entries = read_csv(F / "labels.csv")
        self.assertEqual(len(entries), 12)
        self.assertTrue(all(x["ai_assisted"] == "2" and x["vote1"] == x["vote2"] for x in entries))
        self.assertFalse(any((F / name).exists() for name in ("answers", "review-check.json", "private")))
        for p in F.rglob("*.json"):
            self.assertNotIn("answers", load(p))

    def test_diagnosis_is_not_a_third_decision(self):
        details = load(F / "diagnosis.json")["cases"]
        self.assertEqual(set(details), {r["id"] for r in self.rows})
        self.assertEqual([k for k, o in details.items() if not o["accepts_1_195"]], ["F10"])
        self.assertEqual([k for k, o in details.items() if not o["parent_test_isolated"]], ["F11"])
        self.assertEqual(details["F11"]["parent_test_edited_fields"], [["meshes", "parent"]])

    def test_observed_interface_sample(self):
        ux = load(F / "usability.json")
        self.assertEqual((ux["complete"], ux["not_taken"], ux["observations"]), (1, 3, 8))
        for view in ("raw", "summary"):
            self.assertEqual(ux["scores"][view]["timed"], 4)
        for k, r in zip(SELECTION, ux_rows()):
            self.assertEqual(r["head"], load(E / "frozen" / k / "evidence.json")["head"][:10])

    def test_dashboard_inputs_are_distinct(self):
        from study.site import confirmed_rows
        extra = confirmed_rows()
        self.assertEqual([r["id"] for r in self.rows], [r["id"] for r in extra])
        self.assertTrue(all("C" not in r and "D" not in r for r in extra))
        self.assertEqual([r["id"] for r in extra if r["B"] == "block"], ["F02", "F03", "F06", "F07"])
