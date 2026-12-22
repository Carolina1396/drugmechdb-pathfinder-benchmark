"""Summarize official reports; never substitute a custom pass/fail evaluator."""
import csv
import json
import runpy
import hashlib
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(directory):
    frozen_suite = json.loads((directory / "suite.json").read_text())
    expected_cases = len(frozen_suite["test_cases"])
    existing = ROOT.parents[1] / "pathfinder-assets/summarize_testharness.py"
    # Record the exact analysis code used, including when a report is rebuilt.
    scripts = directory / "scripts"
    scripts.mkdir(exist_ok=True)
    shutil.copy2(__file__, scripts / "summarize.py")
    shutil.copy2(existing, scripts / "summarize_testharness.py")
    runpy.run_path(str(existing))["main"](directory)
    provenance = json.loads((directory / "asset-provenance.json").read_text())
    rows = list(csv.DictReader((directory / "asset_summary.csv").open()))
    groups = defaultdict(list)
    for row in rows:
        row["asset_kind"] = provenance["assets"][row["asset_id"]]["kind"]
        row["included_in_intermediate_recovery"] = row["asset_kind"] != "endpoint_control"
        groups[row["asset_kind"]].append(row)
    with (directory / "asset_summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = json.loads((directory / "summary.json").read_text())
    summary["official_harness_totals"] = dict(summary)
    recovery = [r for r in rows if r["included_in_intermediate_recovery"]]
    excluded = [r for r in rows if not r["included_in_intermediate_recovery"]]
    recovery_cases = {r["case_id"] for r in recovery}
    for filename, selected in (("intermediate_asset_summary.csv", recovery), ("excluded_controls.csv", excluded)):
        with (directory / filename).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(selected)
    summary.update(query_cases=len(recovery_cases), assets=len(recovery),
                   asset_statuses=dict(Counter(r["status"] for r in recovery)),
                   passing_assets_with_first_match_top_10=sum(r["first_matching_rank"] not in ("", "None") and int(r["first_matching_rank"]) <= 10 for r in recovery))
    summary["excluded_controls"] = {"assets": len(excluded), "case_ids": sorted({r["case_id"] for r in excluded}),
                                    "reason": "Direct-only references have no expected intermediates; endpoint presence is not intermediate recovery."}
    summary["ranking_policy"] = "Official ranks retained, including any direct paths in returned results. Direct-only reference controls excluded from recovery totals."
    summary["by_asset_kind"] = {}
    for kind, assets in sorted(groups.items()):
        scored = [float(a["ndcg_at_500"]) for a in assets if a["ndcg_at_500"] not in ("", "None")]
        summary["by_asset_kind"][kind] = {
            "assets": len(assets), "statuses": dict(Counter(a["status"] for a in assets)),
            "scored_assets": len(scored), "mean_ndcg_at_500": sum(scored) / len(scored) if scored else None,
        }
    unresolved, requested, failures = set(), set(), []
    normalization_rows = []
    original_ids = defaultdict(list)
    for original, submitted in provenance["namespace_spellings"].items():
        original_ids[submitted].append(original)
    for path in sorted((directory / "normalization").glob("*.json")):
        evidence = json.loads(path.read_text())
        requested.update(evidence["request"]["curies"])
        if evidence.get("status_code") != 200 or not isinstance(evidence.get("response"), dict):
            failures.append(path.name)
        else:
            unresolved.update(k for k, v in evidence["response"].items() if v is None)
        for curie in sorted(evidence["request"]["curies"]):
            response = evidence.get("response") or {}
            node = response.get(curie) if isinstance(response, dict) else None
            status = "request_failed" if path.name in failures else "resolved" if node else "null" if curie in response else "missing_from_response"
            normalization_rows.append({
                "request_file": path.name, "source_ids": "; ".join(sorted(original_ids.get(curie, []))),
                "submitted_id": curie, "status": status,
                "preferred_id": node["id"]["identifier"] if node else "",
                "preferred_label": node["id"].get("label", "") if node else "",
                "types": "; ".join(node.get("type", [])) if node else "",
            })
    if normalization_rows:
        with (directory / "normalization.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(normalization_rows[0]))
            writer.writeheader()
            writer.writerows(normalization_rows)
    summary["normalization"] = {"distinct_requested": len(requested), "null_ids": sorted(unresolved), "failed_requests": failures}
    summary["complete"] = len(list((directory / "cases").glob("*.json"))) == expected_cases and len(rows) == len(provenance["assets"])
    query_rows = list(csv.DictReader((directory / "query_summary.csv").open()))
    summary["returned_paths"] = sum(int(q["returned_paths"]) for q in query_rows if q["case_id"] in recovery_cases)
    summary["queries_with_http_200"] = sum(q["http_status"] == "200" for q in query_rows)
    summary["queries_with_paths"] = sum(int(q["returned_paths"]) > 0 for q in query_rows)
    summary["valid_service_run"] = summary["complete"] and summary["queries_with_http_200"] == expected_cases and not failures
    summary["analysis_code_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in scripts.glob("*summar*.py")}
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    target = json.loads((directory / "provenance.json").read_text()).get("target", "shepherd-aragorn")
    lines = [f"# DrugMechDB — {target} official Pathfinder intermediate recovery", "",
             f"Main evaluation: **{len(recovery_cases)} pairs / {len(recovery)} intermediate-node assets**. Excluded: **{len(excluded)} endpoint controls** from direct-only references.", "",
             f"Execution record: cases processed **{summary['complete']}**; HTTP 200 **{summary['queries_with_http_200']}/{expected_cases}**; queries returning paths **{summary['queries_with_paths']}/{expected_cases}**; normalization request failures **{len(failures)}**. Original official reports retain all {len(rows)} executed assets.", "",
             "Transport failures are not evidence of biological recovery failure. Read HTTP status and normalization coverage alongside the official statuses below.", "",
             "| Asset kind | Assets | Passed | Failed | Other | Scored | Mean NDCG@500 |", "|---|---:|---:|---:|---:|---:|---:|"]
    if (directory / "statistics.json").exists():
        audit = json.loads((directory / "statistics.json").read_text())
        distinct = audit.get("recovery", {}).get("distinct_intermediate_combined_checks")
        normalized = audit.get("recovery", {}).get("fully_normalized_distinct_combined_checks")
        if distinct is not None and normalized is not None:
            official_passes = summary["by_asset_kind"].get("all_intermediates", {}).get("statuses", {}).get("PASSED", 0)
            collision_passes = official_passes - distinct["statuses"].get("PASSED", 0)
            note = f"[Full count and normalization audit](statistics.md). Among fully normalized combined checks whose expected nodes remain distinct from the endpoints and each other: **{normalized['statuses'].get('PASSED', 0)}/{normalized['checks']} passed**."
            if collision_passes:
                note += f" **{collision_passes} official combined pass(es) have an expected intermediate normalized to an endpoint** and therefore do not establish recovery of that many distinct intermediates. See normalization_collisions.csv."
            lines[2:2] = [note, ""]
    for kind, stats in summary["by_asset_kind"].items():
        if kind == "endpoint_control":
            continue
        counts = stats["statuses"]
        mean = stats["mean_ndcg_at_500"]
        other = stats["assets"] - counts.get("PASSED", 0) - counts.get("FAILED", 0)
        mean_text = f"{mean:.4f}" if mean is not None else "—"
        lines.append(f"| {kind} | {stats['assets']} | {counts.get('PASSED', 0)} | {counts.get('FAILED', 0)} | {other} | {stats['scored_assets']} | {mean_text} |")
    lines += ["", "Statuses and NDCG are from the unmodified official TestHarness. The checks require expected nodes on one returned path, allowing extra nodes and any order. Predicate/direction agreement is not evaluated.", "",
              "Singleton references also serve as all-intermediate checks and are not duplicated in the combined group. Direct-only reference controls are excluded from the main counts and table; see excluded_controls.csv. Combined checks require the reference's expected intermediates and cannot be satisfied by an endpoint-only path unless normalization conflates an expected intermediate with an endpoint.", "",
              "Ranking policy: official returned-path ranks and NDCG are retained. Direct one-edge paths have not been removed from ranked responses. Removing them before ranking would define a different metric from the official suite.", "",
              f"NodeNorm: {len(requested)} distinct requested IDs; {len(unresolved)} returned null; {len(failures)} failed requests. Official fallback retains the submitted ID. Null IDs remain in the suite and denominators. See normalization.csv, summary.json and normalization/.", "",
              "Mean NDCG includes assets with a numeric official score; service/no-result/skipped statuses with no score are reported separately. intermediate_asset_summary.csv contains only the main checks; asset_summary.csv retains every executed asset with an inclusion flag. query_summary.csv retains all executed queries. summary.json separates main totals from official_harness_totals.", "",
              "Evidence: suite.json, asset-provenance.json, provenance.json, dependencies.txt, command.txt, cases/, normalization/, and raw/. Original official reports and harness logs are retained in the source run directories; aggregation.json identifies those directories for a combined evaluation."]
    if (directory / "aggregation.json").exists():
        aggregation = json.loads((directory / "aggregation.json").read_text())
        lines += ["", "Aggregation: " + aggregation["policy"] + " Official statuses and scores are selected per case, never recomputed with a different evaluator. See aggregation.json for source runs; all original attempts are retained."]
    if "cohort_policy" in provenance:
        policy = provenance["cohort_policy"]
        lines += ["", f"Reference eligibility: {policy['min_intermediates']}–{policy['max_intermediates']} intermediates. Selected {policy['selected_pairs']} pairs and {policy['selected_references']} reference sequences before normalization or query results. All references outside that length range were excluded from asset generation."]
    if frozen_suite.get("test_metadata", {}).get("id") == "local_pathfinder":
        lines += ["", "Metadata note: this run's immutable suite snapshot inherited the template's descriptive metadata (local_pathfinder/SMURF). The source is DrugMechDB, as recorded in asset-provenance.json. The maintained asset file corrects that metadata; its test cases and assets are identical to this run's."]
    (directory / "README.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
