"""Summarize a completed recorded TestHarness run without issuing queries.

Run with the TestHarness Python environment. Status and NDCG come from its
saved report; first matching ranks use its own path-reading helper functions.
"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from test_harness.pathfinder_test_runner import (
    merge_expected_nodes,
    path_curies,
    ranked_paths,
    visited_expected_nodes,
)


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(directory):
    target = json.loads((directory / "provenance.json").read_text()).get("target", "shepherd-aragorn") if (directory / "provenance.json").exists() else "shepherd-aragorn"
    suite = json.loads((directory / "suite.json").read_text())
    report = json.loads(next(directory.glob("*radiator_*.json")).read_text())
    recorded = {(r["test_case_id"], r["asset_id"]): r for r in report["results"]}
    assets, queries = [], []
    for case_id, case in suite["test_cases"].items():
        mapping = json.loads((directory / "cases" / f"{case_id}.json").read_text())
        assert len(mapping["query_hashes"]) == 1, "Review multi-query case separately"
        raw_dir = directory / mapping.get("raw_directory", "raw") / str(mapping["query_hashes"][0])
        response = json.loads((raw_dir / "responses.json").read_text())[target]
        body = response.get("response", {})
        message = body.get("message", {})
        paths = ranked_paths(message)
        case_assets = []
        for asset in case["test_assets"]:
            row = recorded[(case_id, asset["id"])]
            agent = next(a for a in row["agents"] if a["agent"] == target)
            expected = merge_expected_nodes([
                [mapping["normalized_curies"].get(curie, curie) for curie in node["ids"]]
                for node in asset["path_nodes"]
            ])
            first_rank = next((
                rank for rank, pid in enumerate(paths, 1)
                if len(visited_expected_nodes(expected, path_curies(message, pid)))
                >= max(1, asset["minimum_required_path_nodes"])
            ), None)
            if response["status_code"] == 200 and agent["status"] in ("PASSED", "FAILED"):
                assert (first_rank is not None) == (agent["status"] == "PASSED"), asset["id"]
            case_assets.append({
                "case_id": case_id,
                "asset_id": asset["id"],
                "name": asset["name"],
                "status": agent["status"],
                "minimum_expected_nodes": asset["minimum_required_path_nodes"],
                "expected_nodes": "; ".join(",".join(sorted(node)) for node in expected),
                "expected_nodes_found": agent.get("expected_nodes_found"),
                "first_matching_rank": first_rank,
                "ndcg_at_500": agent.get("ndcg"),
                "http_status": agent.get("http_status"),
                "error": agent.get("message"),
            })
        assets.extend(case_assets)
        first = case["test_assets"][0]
        counts = Counter(a["status"] for a in case_assets)
        queries.append({
            "case_id": case_id,
            "name": case["name"],
            "source": first["source_input_name"],
            "source_id": first["source_input_id"],
            "target": first["target_input_name"],
            "target_id": first["target_input_id"],
            "assets": len(case_assets),
            "passed": counts["PASSED"],
            "failed": counts["FAILED"],
            "other_statuses": len(case_assets) - counts["PASSED"] - counts["FAILED"],
            "http_status": response["status_code"],
            "response_seconds": response.get("elapsed_s"),
            "returned_paths": len(paths),
            "schema_version": body.get("schema_version"),
            "data_releases": json.dumps(body.get("data_release_versions", {}), sort_keys=True),
        })
    counts = dict(Counter(a["status"] for a in assets))
    original = json.loads((directory / f"{target}_test_report.json").read_text())
    assert all(counts.get(status, 0) == count for status, count in original.items())
    summary = {
        "query_cases": len(queries),
        "assets": len(assets),
        "asset_statuses": counts,
        "http_statuses": dict(Counter(q["http_status"] for q in queries)),
        "returned_paths": sum(q["returned_paths"] for q in queries),
        "passing_assets_with_first_match_top_10": sum(
            a["first_matching_rank"] is not None and a["first_matching_rank"] <= 10
            for a in assets
        ),
        "combined_node_assets": sum(a["minimum_expected_nodes"] > 1 for a in assets),
        "combined_node_assets_passed": sum(
            a["minimum_expected_nodes"] > 1 and a["status"] == "PASSED" for a in assets
        ),
    }
    write_csv(directory / "asset_summary.csv", assets)
    write_csv(directory / "query_summary.csv", queries)
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
