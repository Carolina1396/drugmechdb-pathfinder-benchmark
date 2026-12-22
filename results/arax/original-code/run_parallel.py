"""Run disjoint official-harness shards and retain case-level evidence.

Only transport/normalization failures are retried, never biological misses.
The evaluator and query generator are the unmodified pinned TestHarness.
"""
import argparse
import hashlib
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from combine import normalizations
from run import COMMIT

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def launch(args, output, suite_path, cases, label):
    base = output / "attempts" / label
    command = [sys.executable, str(ROOT / "run.py"), "--harness", str(args.harness.resolve()),
               "--env", args.env, "--target", args.target, "--suite", str(suite_path), "--output-root", str(base), "--cases", *cases]
    with (output / f"{label}.log").open("w") as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"{label} failed: see {label}.log")
    runs = list((base / args.env).iterdir())
    assert len(runs) == 1
    print(f"{label}: {len(cases)} cases completed", flush=True)
    return runs[0]


def load_attempt(run):
    suite = read(run / "suite.json")
    norm = normalizations(run, suite)
    report_path = next(run.glob("*radiator_*.json"))
    report = read(report_path)["results"]
    assert read(run / "provenance.json")["harness_commit"] == COMMIT
    entries = {}
    for cid, case in suite["test_cases"].items():
        mapping = read(run / "cases" / f"{cid}.json")
        assert len(mapping["query_hashes"]) == 1
        raw = run / mapping.get("raw_directory", "raw") / str(mapping["query_hashes"][0])
        response = read(raw / "responses.json")[read(run / "provenance.json").get("target", "shepherd-aragorn")]
        normalization = read(norm[cid])
        needed = set(normalization["request"]["curies"])
        norm_body = normalization.get("response")
        norm_ok = normalization.get("status_code") == 200 and isinstance(norm_body, dict) and needed <= set(norm_body)
        rows = [r for r in report if r["test_case_id"] == cid]
        assert {r["asset_id"] for r in rows} == {a["id"] for a in case["test_assets"]}
        entries[cid] = {"run": run, "case": case, "mapping": mapping, "raw": raw,
                        "normalization": norm[cid], "rows": rows, "report": report_path,
                        "transport_ok": response["status_code"] == 200 and norm_ok}
    return entries


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--suite", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--env", choices=["ci", "test"], default="ci")
    parser.add_argument("--target", choices=["shepherd-aragorn", "shepherd-arax"], default="shepherd-aragorn")
    parser.add_argument("--shards", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    # Fail before starting cases if sandbox DNS cannot reach the services.
    for host in (f"shepherd.{args.env}.transltr.io", f"nodenorm-es.{args.env}.transltr.io"):
        socket.getaddrinfo(host, 443)
    from test_harness.download import _read_test_suite
    assert len(_read_test_suite(args.suite)) == 100
    suite = read(args.suite)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = args.output_root.resolve() / args.env / stamp
    output.mkdir(parents=True)
    for name in ("assets", "scripts", "cases", "raw", "normalization"):
        (output / name).mkdir()
    suite_path = output / "assets" / args.suite.name
    shutil.copy2(args.suite, suite_path)
    shutil.copy2(args.suite.parent / "provenance.json", output / "assets/provenance.json")
    shutil.copy2(suite_path, output / "suite.json")
    shutil.copy2(output / "assets/provenance.json", output / "asset-provenance.json")
    for name in ("run_parallel.py", "run.py", "record.py", "summarize.py", "prepare_length_cohort.py"):
        shutil.copy2(ROOT / name, output / "scripts" / name)
    shared = ROOT.parents[1] / "pathfinder-assets"
    for name in ("run_testharness.py", "summarize_testharness.py"):
        shutil.copy2(shared / name, output / "scripts" / name)
    (output / "command.txt").write_text(shlex.join([sys.executable, *sys.argv]) + "\n")
    provenance = {"started_utc": stamp, "harness_commit": COMMIT, "environment": args.env, "target": args.target,
                  "shards": args.shards, "suite_sha256": hashlib.sha256(suite_path.read_bytes()).hexdigest(),
                  "policy": "Disjoint official-harness case groups. Retry only failed normalization requests or non-200 query transport, up to two times. Null normalization IDs and biological misses are retained without replacement."}
    write(output / "provenance.json", provenance)
    print(output, flush=True)
    case_ids = list(suite["test_cases"])
    selected, attempts, retries = {}, [], []
    with ThreadPoolExecutor(max_workers=args.shards) as pool:
        futures = [pool.submit(launch, args, output, suite_path, case_ids[i::args.shards], f"shard-{i+1}") for i in range(args.shards)]
        for future in as_completed(futures):
            run = future.result()
            entries = load_attempt(run)
            assert not (set(entries) & set(selected))
            selected.update(entries)
            attempts.append(run)
    assert set(selected) == set(case_ids)
    for retry_index in range(1, 3):
        failed = sorted(cid for cid, data in selected.items() if not data["transport_ok"])
        if not failed:
            break
        retries.append({"attempt": retry_index, "case_ids": failed})
        print(f"Retry {retry_index}: {len(failed)} cases with normalization/transport failures", flush=True)
        run = launch(args, output, suite_path, failed, f"retry-{retry_index}")
        entries = load_attempt(run)
        assert set(entries) == set(failed)
        for cid, entry in entries.items():
            assert entry["case"] == suite["test_cases"][cid]
        selected.update(entries)
        attempts.append(run)
    dependencies = {(run / "dependencies.txt").read_text() for run in attempts}
    assert len(dependencies) == 1
    (output / "dependencies.txt").write_text(next(iter(dependencies)))
    all_rows, sources = [], {}
    for cid in case_ids:
        entry = selected[cid]
        assert entry["case"] == suite["test_cases"][cid]
        all_rows.extend(entry["rows"])
        mapping = dict(entry["mapping"])
        original_hash = mapping["query_hashes"][0]
        # Artifact key, not a changed query: scope hashes by case to prevent
        # normalized-identical pairs from overwriting each other's evidence.
        alias = f"{cid}-{original_hash}"
        mapping.update(query_hashes=[alias], original_query_hashes=[original_hash], raw_directory="raw")
        write(output / "cases" / f"{cid}.json", mapping)
        link = output / "raw" / alias
        link.symlink_to(os.path.relpath(entry["raw"], link.parent), target_is_directory=True)
        shutil.copy2(entry["normalization"], output / "normalization" / f"{cid}.json")
        sources[cid] = {"run": os.path.relpath(entry["run"], output), "original_query_hash": original_hash,
                        "normalization": os.path.relpath(entry["normalization"], output), "transport_ok": entry["transport_ok"]}
    report_paths = sorted({e["report"] for e in selected.values()})
    aggregation = {"policy": provenance["policy"], "retries": retries, "case_sources": sources,
                   "source_reports": [{"path": os.path.relpath(p, output), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in report_paths]}
    write(output / "aggregation.json", aggregation)
    write(output / "combined_radiator_reports.json", {"results": all_rows, "source_reports": aggregation["source_reports"]})
    write(output / f"{args.target}_test_report.json", dict(Counter(r["status"] for r in all_rows)))
    provenance.update(finished_utc=datetime.now(timezone.utc).isoformat(), attempts=len(attempts),
                      unresolved_transport_cases=[c for c, e in selected.items() if not e["transport_ok"]])
    write(output / "provenance.json", provenance)
    subprocess.run([sys.executable, str(ROOT / "summarize.py"), str(output)], check=True)
    if not provenance["unresolved_transport_cases"]:
        with (output / "statistics.log").open("w") as log:
            subprocess.run([sys.executable, str(ROOT / "statistics.py"), str(output)], stdout=log, check=True)
        subprocess.run([sys.executable, str(ROOT / "summarize.py"), str(output)], check=True)
    print(f"Completed: {output}", flush=True)


if __name__ == "__main__":
    main()
