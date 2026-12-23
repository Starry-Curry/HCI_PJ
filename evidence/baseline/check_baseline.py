"""Read-only Lab2 feasibility check. Run with Python 3.11+, no API or Blender."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
PACKER = "c8fa7f7e61b0e01b4b78cb3de1da21c11f683bd6cf7c52d5e12ef68aae1330f7"
RUNS = {"task1": "20261026_205107_530394", "task2": "20261026_220011_529377"}
ASSET = "Yushu-G1-2.glb"


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def probe(lab: Path, root: Path) -> list[dict]:
    # Only run the examined packer, in an empty scratch project containing a
    # subset of the two completed runs. Never execute in the original lab.
    script = root / "scripts" / "package_submission.py"
    script.parent.mkdir()
    script.write_bytes((lab / "scripts" / script.name).read_bytes())
    if digest(script.read_bytes()) != PACKER:
        raise RuntimeError("Lab2 packer differs from the inspected version.")
    ws = root / "workspaces" / "self"
    ws.mkdir(parents=True)
    source = lab / "workspaces" / "self" / ASSET
    original = source.read_bytes()
    shutil.copyfile(source.with_name("final_scene.blend"), ws / "final_scene.blend")
    for task, run_id in RUNS.items():
        src, dst = lab / "runs" / run_id, root / "runs" / run_id
        dst.mkdir(parents=True)
        meta = read(src / "summary.json")
        if meta["task"] != task or meta["status"] != "completed":
            raise RuntimeError("Run status changed.")
        write(dst / "summary.json", dict(task=task, status=meta["status"], workspace=str(ws)))
        name = task + "_validation.json"
        shutil.copyfile(src / name, dst / name)
    shot = Path("screenshots/blender_window.png")
    (root / "runs" / RUNS["task2"] / shot).parent.mkdir()
    shutil.copyfile(lab / "runs" / RUNS["task2"] / shot, root / "runs" / RUNS["task2"] / shot)
    report = root / "probe.md"
    report.write_text("Local feasibility fixture only.", encoding="utf-8")
    vpath = root / "runs" / RUNS["task1"] / "task1_validation.json"
    valid = read(vpath)
    if not valid["task1_checks_passed"] or valid["sha256"] != digest(original):
        raise RuntimeError("Cannot verify original positive control.")
    rows = []
    for key in ("unchanged", "explicit_failure", "changed_after_validation", "missing_digest"):
        record = dict(valid)
        blob = original
        if key == "changed_after_validation":
            blob = original[:-1] + bytes([original[-1] ^ 1])
        if key == "missing_digest":
            record.pop("sha256")
        if key == "explicit_failure":
            record["task1_checks_passed"] = False
        (ws / ASSET).write_bytes(blob)
        write(vpath, record)
        start = time.perf_counter()
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(script),
                               "--student-id", key, "--report", str(report)],
                              cwd=root, capture_output=True, timeout=60)
        elapsed = round(time.perf_counter() - start, 3)
        output = root / "submission" / (key + "_Lab2.zip")
        result = dict(case=key, exit_code=proc.returncode, seconds=elapsed,
                      validation_passed=record["task1_checks_passed"],
                      recorded_sha256=record.get("sha256"), input_sha256=digest(blob),
                      archive_created=output.is_file(), complete=None, archived_sha256=None)
        if proc.returncode == 0:
            with zipfile.ZipFile(output) as archive:
                prefix = key + "_Lab2/"
                result["complete"] = json.loads(archive.read(prefix + "SUBMISSION_STATUS.json"))["complete"]
                result["archived_sha256"] = digest(archive.read(prefix + "results/" + ASSET))
            if result["archived_sha256"] != digest(blob):
                raise RuntimeError("Output bytes differ from the temporary input.")
        elif b"task1 actual successful validation" in proc.stderr and not output.exists():
            result["reason"] = "Required successful validation absent"
        else:
            raise RuntimeError(proc.stderr.decode("utf-8", "replace")[-500:])
        rows.append(result)
    if digest(source.read_bytes()) != valid["sha256"]:
        raise RuntimeError("Original source changed during probe.")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab2", type=Path, default=HERE.parents[1] / "Lab" / "Lab2")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="probe-", dir=HERE) as temp_dir:
        scratch = Path(temp_dir).resolve()
        if scratch.parent != HERE:
            raise RuntimeError("Unexpected scratch directory.")
        results = probe(args.lab2.resolve(), scratch)
    write(HERE / "baseline_probe.json", {
        "scope": "Local feasibility only. Controlled perturbations, no formal or CI results.",
        "fixture": "Original packer, GLB, scene, screenshot and validations. Reduced run metadata, placeholder report.",
        "python": sys.version.split()[0], "script_sha256": PACKER, "source_runs": RUNS, "observations": results})
    for row in results:
        print(row["case"], row["exit_code"], row["complete"], row["seconds"])
