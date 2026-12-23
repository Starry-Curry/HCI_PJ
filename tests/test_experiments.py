"""Tamper, source separation and reproducibility tests using the archived runs."""
from pathlib import Path
import tempfile
import unittest
import shutil

from gate.check import compute as gate_check
from gate.reviewer import load
from study.audit import repeat_keys, verify_trial
from study.analysis import analyze
from study.formal import approve
from study.reproduce import reconcile
from study.run import cases
from study.verify import E, compute, metrics


class TestExperiments(unittest.TestCase):
    def test_repeat_split(self):
        keys = repeat_keys()
        self.assertEqual(len(set(keys)),12)
        self.assertEqual(sum(r["expected"]=="block" for r in cases() if r["id"] in keys),6)

    def test_archived_usage(self):
        result=verify_trial(E/"live/main/R24",E/"frozen/R24")
        self.assertGreater(result["usage"]["output_tokens"],0)
        self.assertEqual(result["risk"],"high")

    def test_prompt_change(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"R24"
            shutil.copytree(E/"live/main/R24",p)
            (p/"input.txt").write_text("truncated","utf8")
            with self.assertRaisesRegex(ValueError,"prompt"):
                verify_trial(p,E/"frozen/R24")

    def test_current_decision(self):
        for k,expected in [("R38","block"),("R24","review"),("R06","review")]:
            folder=E/"frozen"/k
            head=load(folder/"evidence.json")["head"]
            result=gate_check(folder,head,load(E/"live/main"/k/"review.json"))
            self.assertTrue(result["review_valid"])
            self.assertEqual(result["action"],expected)
            self.assertIsNone(result["human"])

    def test_reconcile_all(self):
        for row in cases():
            k=row["id"]
            d=reconcile(E/"frozen"/k,E/"live/main")
            self.assertIn(d["D"],["pass","block","review"])

    def test_archived_metrics(self):
        rows,report=compute()
        self.assertEqual(report,load(E/"summary/metrics.json"))
        self.assertEqual(report["source"],"live")
        self.assertEqual(len(rows),48)
        self.assertGreater(report["all"]["D"]["median_component_sum_seconds"],0)
        self.assertIsNone(report["all"]["D"]["median_seconds"])

    def test_paired_transitions(self):
        rows,report=compute()
        analysis=analyze(rows,E/"live/main")
        self.assertEqual(analysis,load(E/"summary/analysis.json"))
        self.assertEqual(analysis["what_if_skip_deterministic_failures"]["keep"],34)
        self.assertEqual(len(analysis["all"]["extra_intercepts"]),
                         report["all"]["B"]["FN"]-report["all"]["D"]["FN"])

    def test_missing_labels_do_not_qualify(self):
        empty={r["id"]:dict(status="missing",replies={}) for r in cases()}
        with self.assertRaisesRegex(ValueError,"Missing independent"):
            approve(empty,{})

    def test_uncertain_counts_as_interception(self):
        samples=[dict(D="review",expected=v) for v in ("pass","block")]
        result=metrics(samples,"D")
        self.assertEqual((result["TP"],result["FP"],result["FN"],result["TN"]),(1,1,0,0))
        self.assertEqual(result["review_rate"],1)
