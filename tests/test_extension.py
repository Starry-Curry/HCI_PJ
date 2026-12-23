"""Offline checks. No participant or new model results are generated here."""
import csv
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from study.confirm import NAMES, packet, evaluate, build
from study.history import SAMPLES, HERE
from study.history_judge import verify
from study.judge import assess, opinions
from study.verify import E
from gate.reviewer import load


class TestExtension(unittest.TestCase):
    def test_real_history(self):
        sources=load(HERE/"sources.json")
        result=load(E/"history.json")
        self.assertEqual(len(SAMPLES),6)
        self.assertEqual(len({c["head"] for c in sources["changes"]}),6)
        self.assertEqual(result["count"],24)
        self.assertEqual(result["totals"],dict(base_normal=6,head_normal=6,base_boundary=0,head_boundary=6))
        self.assertTrue(all(r["elapsed"]>0 and r["exit"]==0 for r in result["rows"]))

    def test_anonymous_pairs(self):
        folder=E/"history_judge"
        self.assertEqual(verify(folder),load(folder/"summary.json"))
        self.assertEqual(Counter(load(p)["sides"]["A"] for p in folder.glob("W*.json")),{"head":3,"base":3})

    def test_judge_binding(self):
        folder=E/"judge"
        self.assertEqual(assess(folder),load(folder/"summary.json"))
        with (folder/"opinions.csv").open(encoding="utf-8-sig") as f:
            rows=list(csv.DictReader(f))
        original=opinions()
        self.assertEqual(len(rows),48)
        for row in rows:
            self.assertEqual(row,{k:str(v) for k,v in original[row["id"]].items()})
            self.assertEqual(row["source"],"automated_llm_judge")

    def test_participant_allocation(self):
        doc=packet()
        self.assertEqual(set(doc["roles"]),set(NAMES))
        self.assertEqual(Counter(k for r in doc["roles"].values() for k in r["cases"]),{k:2 for k in doc["items"]})
        self.assertEqual(len(doc["items"]),12)
        for s in ['"expected":','"verdict":','"label":','"finding":','"agreement":']:
            self.assertNotIn(s,build())

    def test_balanced_ux(self):
        assignments=packet()["roles"]
        for person in assignments.values():
            self.assertEqual(sorted(i for i,m in person["ux"]),list(range(1,9)))
            self.assertEqual(Counter(m for i,m in person["ux"]),{"summary":4,"raw":4})
        totals=Counter(pair for v in assignments.values() for pair in v["ux"])
        self.assertEqual(len(totals),16)
        self.assertTrue(all(n==2 for n in totals.values()))

    def test_automated_review_is_not_a_ballot(self):
        from study.confirm import collect
        with self.assertRaisesRegex(ValueError,"non-member"):
            collect(E/"judge")

    def test_no_ballots_no_evaluation(self):
        from study.confirm import collect
        with tempfile.TemporaryDirectory() as folder:
            status=collect(Path(folder))
            self.assertEqual(status["participants"],0)
            self.assertEqual(set(status["items"].values()),{"missing"})
            self.assertEqual(status["ux"],{})
