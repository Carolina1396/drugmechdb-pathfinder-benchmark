"""Run the pinned official harness, preserving all evidence in a fresh folder."""
import argparse
import hashlib
import json
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMMIT = "1e5f7268305fcb08e550b9f4c2153c2ad6e471af"


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--env", choices=["ci", "test"], default="ci")
    parser.add_argument("--target", choices=["shepherd-aragorn", "shepherd-arax"], default="shepherd-aragorn")
    parser.add_argument("--cases", nargs="+", help="Explicit cases for a recorded supplemental run")
    parser.add_argument("--suite", type=Path, default=ROOT.parent / "inputs/cohort/assets/drugmechdb_3to3_intermediates_100.json")
    parser.add_argument("--output-root", type=Path, default=ROOT.parent / "work/runs")
    args = parser.parse_args()
    checkout = args.harness.resolve()
    assert subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip() == COMMIT
    assert not subprocess.check_output(["git", "-C", str(checkout), "status", "--porcelain"], text=True).strip()
    import test_harness
    assert Path(test_harness.__file__).resolve().is_relative_to(checkout)
    from test_harness.download import _read_test_suite
    suite = args.suite.resolve()
    assert len(_read_test_suite(suite)) == 100
    suite_data = json.loads(suite.read_text())
    asset_provenance = json.loads((suite.parent / "provenance.json").read_text())
    if args.cases:
        assert set(args.cases) <= set(suite_data["test_cases"])
        suite_data["test_cases"] = {k: v for k, v in suite_data["test_cases"].items() if k in args.cases}
        asset_provenance["assets"] = {k: v for k, v in asset_provenance["assets"].items() if v["pair_id"] in args.cases}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = args.output_root.resolve() / args.env / stamp
    output.mkdir(parents=True)
    (output / "suite.json").write_text(json.dumps(suite_data, indent=2) + "\n")
    (output / "asset-provenance.json").write_text(json.dumps(asset_provenance, indent=2) + "\n")
    frozen_assets = output / "assets"
    frozen_assets.mkdir()
    suite_id = suite_data["id"]
    shutil.copy2(output / "suite.json", frozen_assets / f"{suite_id}.json")
    scripts = output / "scripts"
    scripts.mkdir()
    for name in ("prepare.py", "run.py", "record.py", "summarize.py"):
        shutil.copy2(ROOT / name, scripts / name)
    if "cohort_policy" in asset_provenance:
        shutil.copy2(ROOT / "prepare_length_cohort.py", scripts / "prepare_length_cohort.py")
    command = [sys.executable, str(ROOT / "record.py"), "--env", args.env,
               "--local", "--target", args.target, "--target_url",
               f"https://shepherd.{args.env}.transltr.io/{args.target.removeprefix('shepherd-')}", "--trapi_version", "2.0.0",
               "--json_output", "--output_dir", str(output), "load", suite_id,
               "--tests_dir", str(frozen_assets)]
    (output / "command.txt").write_text(shlex.join(command) + "\n")
    (output / "dependencies.txt").write_text(subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True))
    provenance = {"started_utc": stamp, "harness_commit": COMMIT, "environment": args.env, "target": args.target,
                  "suite_sha256": hashlib.sha256((output / "suite.json").read_bytes()).hexdigest(),
                  "selected_case_ids": list(suite_data["test_cases"]), "command": command}
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(output, flush=True)
    with (output / "harness.log").open("w") as log:
        result = subprocess.run(command, cwd=output, stdout=log, stderr=subprocess.STDOUT)
    provenance.update(finished_utc=datetime.now(timezone.utc).isoformat(), exit_code=result.returncode)
    (output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    if result.returncode == 0:
        subprocess.run([sys.executable, str(ROOT / "summarize.py"), str(output)], check=True)
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
