"""Audit the sealed 12 changes and optionally rerun them without access to member forms."""
import argparse
import csv
import datetime
import importlib.util
import json
import math
import subprocess
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

from gate.engine import binding, rules
from gate.reviewer import load, save
from study.confirm import BUNDLE, packet, protocol, verify_sources
from study.oracle import inspect
from study.run import ROOT, job, materialize
from study.verify import E, check, metrics

F = E / "confirmation"


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check_runtime(log, ev, key):
    for group in "AB":
        data = log[group]
        check(data["fingerprint"] == binding(ev), key + " input binding")
        check(math.isfinite(data["seconds"]) and data["seconds"] > 0, key + " duration")
        commands = data["log"]
        check(len(commands) == 2 and all(step["exit"] == 0 for step in commands), key + " subprocess")
        check(commands[0]["command"][-2:] == [ev["base"], ev["head"]], key + " command")
        findings = rules(ev, "1.1") if group == "B" else []
        check(data["issues"] == findings, key + " findings")
        want = "block" if findings else ev["legacy"]
        check(data["verdict"] == want, key + " decision")
    check(log["version"] == "1.1", key + " version")


def audit():
    plan = protocol()["changes"]
    receipts = load(F / "crosscheck.json")
    start, end = load(F / "start.json"), load(F / "end.json")
    check(start["study"] == receipts["study"] == packet()["study"], "study changed")
    check(start["approval"] == receipts["review_check_digest"], "review receipt")
    check(datetime.datetime.fromisoformat(start["utc"]) <= datetime.datetime.fromisoformat(end["utc"]), "times")
    pairs, labels = read_csv(F / "pairs.csv"), read_csv(F / "labels.csv")
    check(len(pairs) == len(labels) == len(plan) == end["n"], "incomplete archive")
    reviewers = set()
    for i, (item, row, votes) in enumerate(zip(plan, pairs, labels)):
        k, base, head = item["key"], item["base"], item["head"]
        log = load(F / k / "run.json")
        ev = load(F / k / "evidence.json")
        probe = load(F / k / "contract.json")
        check(k == row["id"] == votes["id"] == log["id"], "index mismatch")
        check(item["split"] == votes["split"] == row["split"], k + " split")
        check(base == ev["base"] == log["base"] == row["base"], k + " base")
        check(head == ev["head"] == ev["checkout"] == log["head"] == row["head"] == votes["head"], k + " head")
        check(votes["reviewers"] == item["pair"] and votes["basis"].strip(), k + " review pair")
        reviewers.update(votes["reviewers"])
        check(votes["result"] == "agree" and votes["ai_assisted"] == "2", k + " assistance")
        check(votes["vote1"] == votes["vote2"] == row["expected"] == item["expected"] == probe["verdict"], k + " label")
        check(("block" if probe["failures"] else "pass") == probe["verdict"], k + " behavior")
        check(log["order"] == row["order"] == ("BA" if i % 2 else "AB"), k + " execution order")
        check_runtime(log, ev, k)
        for g in "AB":
            row[g + "_seconds"] = float(row[g + "_seconds"])
            check((row[g], row[g + "_seconds"]) == (log[g]["verdict"], log[g]["seconds"]), k + " result")
    check(len(reviewers) == receipts["participants"] == 4, "participants")
    check(2 * len(labels) == receipts["decisions"] == receipts["assisted"], "forms")
    check(receipts["agree"] == len(labels) and receipts["unresolved"] == 0, "review status")
    check(end["outcomes"] == binding(pairs), "sealed rows")
    results = {s: {g: metrics([r for r in pairs if s == "all" or r["split"] == s], g)
                   for g in "AB"} for s in ("dev", "reserved", "all")}
    check(results == load(F / "metrics.json"), "metrics changed")
    return pairs, results


def diagnostic(path):
    """Additional checks chosen after reading the results. Do not alter A/B."""
    spec = importlib.util.spec_from_file_location("followup", path / "pipeline.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    good = m.Model()
    accepted = m.validate(replace(good, height=1.195), "normal")
    observed = []

    def capture(sample, profile):
        observed.append(sorted(key for key, value in asdict(sample).items() if value != getattr(good, key)))
        return m.validate(sample, profile)

    m.TESTS["parent"](capture)
    return {"accepts_1_195": accepted, "parent_test_edited_fields": observed,
            "parent_test_isolated": observed == [["parent"]]}


def replay(rows, out):
    check(not out.exists() and out.resolve().is_relative_to((ROOT / "runtime").resolve()), "choose a new runtime directory")
    verify_sources()
    out.mkdir(parents=True)
    followup = {}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        db = tmp / "commits.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(BUNDLE), str(db)], check=True)
        for row in rows:
            k, base, head = row["id"], row["base"], row["head"]
            target = out / k
            mat = materialize(db, base, head, target)
            check((target / "change.diff").read_bytes() == (F / k / "change.diff").read_bytes(), k + " diff")
            log = dict(id=k, base=base, head=head, order=row["order"], version="1.1")
            for g in row["order"]:
                path = tmp / (k + g)
                ev, log[g] = job(path, base, head, mat, g == "B", "1.1")
                check(ev == load(F / k / "evidence.json") and log[g]["verdict"] == row[g], k + " replay mismatch")
            check_runtime(log, ev, k)
            probe = inspect(path, base, head)
            check(probe == load(F / k / "contract.json"), k + " behavioral probe mismatch")
            save(target / "run.json", log)
            save(target / "evidence.json", ev)
            save(target / "contract.json", probe)
            followup[k] = diagnostic(path)
            print(k, row["order"], "A", row["A"], "B", row["B"], flush=True)
    post = dict(scope="Post-hoc diagnosis only, excluded from the frozen decisions and times.", cases=followup)
    save(out / "diagnosis.json", post)
    if (F / "diagnosis.json").is_file():
        check(load(F / "diagnosis.json") == post, "follow-up changed")
    save(out / "replay.json", dict(n=len(rows), matched=True, sealed=binding(rows)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, metavar="runtime/NEW")
    args = parser.parse_args()
    data, stats = audit()
    print("Verified 12 paired changes and 24 recorded reviews.", json.dumps(stats["all"]), flush=True)
    if args.replay:
        replay(data, args.replay)
