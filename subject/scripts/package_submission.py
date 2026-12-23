"""Package code, modified skills and selected actual results, excluding environments/keys."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--student-id", required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--workspace", type=Path, default=ROOT / "workspaces/self")
    parser.add_argument("--allow-incomplete", action="store_true", help="Create a clearly labelled draft/source bundle, not a complete lab submission")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.student_id):
        parser.error("Use a student ID containing letters, digits, _ or -.")
    workspace = args.workspace if args.workspace.is_absolute() else ROOT / args.workspace
    workspace = workspace.resolve()
    workspace.relative_to(ROOT)
    runs = {}
    for summary_path in sorted((ROOT / "runs").glob("*/summary.json")):
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        if summary.get("task") in {"task1", "task2"} and summary.get("workspace") == str(workspace) and summary.get("status") == "completed":
            runs[summary["task"]] = summary_path.parent
    missing = []
    for name in ("Yushu-G1-2.glb", "final_scene.blend"):
        if not (workspace / name).is_file(): missing.append(name)
    for task, flag in (("task1", "task1_checks_passed"), ("task2", "task2_numeric_checks_passed")):
        path = runs.get(task, ROOT / "runs/_missing") / (task + "_validation.json")
        if not path.is_file() or not json.loads(path.read_text(encoding="utf-8")).get(flag):
            missing.append(task + " actual successful validation")
    task2 = runs.get("task2")
    if not task2 or not (task2 / "screenshots/blender_window.png").is_file():
        missing.append("task2 full-window screenshot")
    if not args.report or not args.report.is_file(): missing.append("student experiment report")
    if missing and not args.allow_incomplete:
        parser.error("Submission is incomplete: " + ", ".join(missing) + ". Use --allow-incomplete only for a draft source bundle.")
    suffix = "_Lab2_DRAFT.zip" if missing else "_Lab2.zip"
    destination = ROOT / "submission" / (args.student_id + suffix)
    destination.parent.mkdir(exist_ok=True)
    prefix = args.student_id + "_Lab2/"
    entries = []
    for name in ("lab2_agent", "scripts", "tests", "config", "prompts", "docs"):
        entries += [(p, name + "/" + p.relative_to(ROOT / name).as_posix()) for p in (ROOT / name).rglob("*") if p.is_file()]
    entries += [(p, "skills/" + p.relative_to(ROOT / ".agents/skills").as_posix()) for p in (ROOT / ".agents/skills").rglob("*") if p.is_file()]
    for name in ("blender_coding_agent.py", "coding_agent_porting-windows-providers.py", "repeated-code-blocks-codex-comparison.md", "requirements.txt", "requirements.lock.txt", "README.md", "AGENTS.md", ".env.example", ".gitignore"):
        if (ROOT / name).is_file(): entries.append((ROOT / name, name))
    if (ROOT / ".codex/config.toml").is_file():
        entries.append((ROOT / ".codex/config.toml", ".codex/config.toml"))
    for name in ("mcp-for-blender", "cc-blender-skill"):
        for source in (ROOT / "vendor" / name).glob("LICENSE*"):
            if source.is_file(): entries.append((source, "third_party_licenses/" + name + "/" + source.name))
    for source in workspace.rglob("*"):
        if source.is_file() and source.suffix.lower() in {".py", ".json", ".glb", ".blend", ".md"} and ".git" not in source.parts:
            entries.append((source, "results/" + source.relative_to(workspace).as_posix()))
    for task, folder in runs.items():
        entries += [(p, "runs/" + task + "/" + p.relative_to(folder).as_posix()) for p in folder.rglob("*") if p.is_file()]
        # Include predecessor failures for a continued experiment. Keep their
        # real status; the successful continuation must not hide interventions.
        seen = {folder.name}
        current = folder
        while (current / "summary.json").is_file():
            previous = json.loads((current / "summary.json").read_text(encoding="utf-8")).get("continuation_of")
            if not previous or previous in seen or not re.fullmatch(r"\d{8}_\d{6}_\d{6}", previous):
                break
            seen.add(previous)
            current = ROOT / "runs" / previous
            entries += [(p, "runs/" + task + "_prior_" + previous + "/" + p.relative_to(current).as_posix())
                        for p in current.rglob("*") if p.is_file()]
    if args.report and args.report.is_file():
        entries.append((args.report, args.student_id + "_Lab2_report" + args.report.suffix))
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for source, name in entries:
            if "__pycache__" in source.parts or (source.name.startswith(".env") and source.name != ".env.example") or source.suffix in {".pyc", ".sqlite3", ".sqlite3-wal", ".sqlite3-shm"}:
                continue
            archive.write(source, prefix + name)
        archive.writestr(prefix + "SUBMISSION_STATUS.json", json.dumps({"complete": not missing, "missing": missing,
            "note": "Screenshots require human review; numeric validation cannot establish visual quality. Environments/cache/vendor Git histories and credentials are excluded."}, ensure_ascii=False, indent=2))
    print(destination)
    if missing: print("DRAFT only. Missing:", ", ".join(missing))
    return destination


if __name__ == "__main__":
    main()
