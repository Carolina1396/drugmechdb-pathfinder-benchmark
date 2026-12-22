"""Explain evaluation denominators using frozen evidence; no service calls."""
import csv
import hashlib
import json
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from test_harness.pathfinder_test_runner import ranked_paths, path_curies, merge_expected_nodes
from test_harness.trapi import binding_ids


def read(path):
    return json.loads(path.read_text())


def render_report(stats):
    c, n, recovery = stats["cohort"], stats["normalization"], stats["recovery"]
    paths = stats["returned_paths"]
    lines = ["# DrugMechDB evaluation: counts and normalization", "",
             "A case is a drug–disease pair; a reference is a source node sequence; a returned path is a candidate; a check tests expected-node presence on one returned path. This audit uses frozen evidence and does not change official scores.", "",
             "| Cohort | Count |", "|---|---:|",
             f"| Queried pairs | {c['selected_pairs']} |", f"| Included pairs | {c['main_pairs']} |",
             f"| Distinct submitted drug IDs | {c['distinct_drug_ids']} |", f"| Distinct submitted disease IDs | {c['distinct_disease_ids']} |",
             f"| Source records represented | {c['source_records']} |", f"| Reference node sequences | {c['distinct_reference_node_sequences']} |",
             f"| Multihop references | {c['multihop_references']} |", f"| Direct references excluded | {c['direct_references']} |", "",
             "| Returned paths | Included pairs | Excluded controls |", "|---|---:|---:|"]
    for label, suffix in (("All", "all_paths"), ("Direct", "direct_paths"), ("Multihop", "multihop_paths")):
        lines.append(f"| {label} | {paths.get('included_pairs_' + suffix, 0):,} | {paths.get('excluded_controls_' + suffix, 0):,} |")
    lines += ["", "Returned-path count distribution (paths per query → number of queries): " + json.dumps(stats["query_path_count_distribution"], sort_keys=True) + ". These are path entries within queries, not globally deduplicated mechanisms. Direct paths retain their official positions in ranking.", "",
              "| Normalization | Resolved | Unresolved |", "|---|---:|---:|",
              f"| Distinct submitted IDs | {n['resolved_ids']} | {n['unresolved_ids']} |",
              f"| Distinct endpoint IDs | {n['distinct_endpoint_ids']-len(n['unresolved_endpoint_ids'])} | {len(n['unresolved_endpoint_ids'])} |",
              f"| Distinct expected intermediate IDs | {n['distinct_expected_intermediate_ids']-len(n['unresolved_intermediate_ids'])} | {len(n['unresolved_intermediate_ids'])} |", "",
              f"{n['endpoint_positions_resolved']}/{2*c['selected_pairs']} endpoint occurrences resolved. {n['main_cases_all_expected_intermediates_normalized']}/{c['main_pairs']} included cases have all expected intermediates normalized. {n['multihop_references_all_intermediates_normalized']}/{c['multihop_references']} multihop references have all expected intermediate IDs resolved.", "",
              "The official harness normalizes query endpoints and expected nodes with gene/protein and drug/chemical conflation. It does not independently normalize every returned graph node. Nulls retain their submitted IDs. Normalization success means a preferred ID was supplied, not independent validation of biological identity.", "",
              "| Check | All checks: passed / total | Fully normalized: passed / total | With unresolved ID: passed / total |", "|---|---:|---:|---:|"]
    for kind in ("singleton", "all_intermediates"):
        yes = n["checks_by_normalization"][kind + "_fully_normalized"]
        no = n["checks_by_normalization"][kind + "_has_unresolved_id"]
        passed = yes["statuses"].get("PASSED", 0) + no["statuses"].get("PASSED", 0)
        lines.append(f"| {kind} | {passed}/{yes['checks']+no['checks']} | {yes['statuses'].get('PASSED', 0)}/{yes['checks']} | {no['statuses'].get('PASSED', 0)}/{no['checks']} |")
    lines += ["", "The fully normalized subset is a coverage diagnostic; the official denominators retain unresolved IDs.", "",
              f"At least one expected intermediate was recovered for **{recovery['main_cases_with_any_singleton_pass']}/{c['main_pairs']} pairs**. A full reference intermediate set was found together for **{recovery['multihop_reference_statuses'].get('PASSED', 0)}/{c['multihop_references']} multihop references**. These checks allow extra nodes and any order; predicates and directions are not checked.", "",
              "| Expected intermediates per reference | Reference count |", "|---|---:|"]
    for count, number in sorted(c["reference_intermediate_count_distribution"].items(), key=lambda x: int(x[0])):
        lines.append(f"| {count} | {number} |")
    over = sum(v for k, v in c["reference_intermediate_count_distribution"].items() if int(k) > 3)
    lines += ["", f"References with more than three intermediates: **{over}**. Observed returned-path intermediate counts: {json.dumps(stats['main_returned_path_intermediate_count_distribution'], sort_keys=True)}.", "",
              f"Checks where normalization collapsed expected nodes below the required count: **{len(n['checks_collapsed_below_required_node_count'])}**. Checks where a normalized expected node matches a query endpoint: **{len(n['checks_with_expected_node_matching_endpoint'])}**. See statistics.json for asset IDs; official behavior is retained.", "",
              "Additional identity audit of combined checks (official results above remain unchanged):", "",
              "| Subset | Checks | Official status counts |", "|---|---:|---|",
              f"| Expected nodes remain distinct from each other and the endpoints | {recovery['distinct_intermediate_combined_checks']['checks']} | {json.dumps(recovery['distinct_intermediate_combined_checks']['statuses'], sort_keys=True)} |",
              f"| All IDs resolve and expected nodes remain distinct from each other and the endpoints | {recovery['fully_normalized_distinct_combined_checks']['checks']} | {json.dumps(recovery['fully_normalized_distinct_combined_checks']['statuses'], sort_keys=True)} |", "",
              "These are disclosed diagnostic subsets, not changes to official pass/fail. An official check can count a normalized expected node that equals the drug or disease endpoint; that is not a distinct intermediate. See normalization_collisions.csv.", "",
              "See README.md for official pass/fail and NDCG. Detail: statistics.json, case_statistics.csv, reference_statistics.csv, asset_normalization_statistics.csv. Reproduce with `statistics.py <evaluation-directory>` in the pinned TestHarness environment."]
    return "\n".join(lines) + "\n"


def main(directory):
    (directory / "scripts").mkdir(exist_ok=True)
    shutil.copy2(__file__, directory / "scripts/statistics.py")
    suite = read(directory / "suite.json")
    provenance = read(directory / "asset-provenance.json")
    assets = list(csv.DictReader((directory / "asset_summary.csv").open()))
    results = {r["asset_id"]: r for r in assets}
    branches = {}
    for info in provenance["assets"].values():
        for ref in info["references"]:
            branches[(info["pair_id"], ref["reference_id"], ref["branch"])] = ref["source_node_sequence"]
    for ref in provenance["direct_references"]:
        branches[(ref["pair_id"], ref["reference_id"], ref["branch"])] = ref["source_node_sequence"]
    normalizations = {f.stem: read(f) for f in (directory / "normalization").glob("*.json")}
    # Combined evaluations name the frozen normalization records by case id.
    assert set(normalizations) == set(suite["test_cases"])
    id_states = defaultdict(set)
    endpoint_ids, intermediate_ids, drug_ids, disease_ids = set(), set(), set(), set()
    endpoint_positions_resolved = 0
    case_rows, asset_rows, reference_rows = [], [], []
    path_counts = Counter()
    path_intermediates = Counter()
    for cid, case in suite["test_cases"].items():
        norm = normalizations[cid]["response"]
        for curie, value in norm.items():
            id_states[curie].add("resolved" if value else "null")
        first = case["test_assets"][0]
        endpoints = {first["source_input_id"], first["target_input_id"]}
        endpoint_ids.update(endpoints)
        drug_ids.add(first["source_input_id"])
        disease_ids.add(first["target_input_id"])
        endpoint_positions_resolved += sum(norm.get(i) is not None for i in endpoints)
        expected_ids = {i for a in case["test_assets"] if provenance["assets"][a["id"]]["kind"] != "endpoint_control" for n in a["path_nodes"] for i in n["ids"]}
        intermediate_ids.update(expected_ids)
        null_expected = {i for i in expected_ids if norm.get(i) is None}
        control = not expected_ids
        mapping = read(directory / "cases" / f"{cid}.json")
        assert len(mapping["query_hashes"]) == 1
        raw = directory / mapping.get("raw_directory", "raw") / str(mapping["query_hashes"][0])
        message = read(raw / "responses.json")[read(directory / "provenance.json").get("target", "shepherd-aragorn")]["response"]["message"]
        qpath = next(iter(message["query_graph"]["paths"].values()))
        if message.get("results"):
            bindings = message["results"][0]["node_bindings"]
            endpoint_nodes = set(binding_ids(bindings[qpath["subject"]])) | set(binding_ids(bindings[qpath["object"]]))
        else:
            endpoint_nodes = {mapping["normalized_curies"].get(i, i) for i in endpoints}
        paths = ranked_paths(message)
        direct, malformed = 0, 0
        for path_id in paths:
            nodes = path_curies(message, path_id)
            if not endpoint_nodes <= nodes:
                malformed += 1
            if nodes == endpoint_nodes:
                direct += 1
            if not control:
                path_intermediates[len(nodes - endpoint_nodes)] += 1
        assert not malformed, (cid, malformed)
        scope = "excluded_controls" if control else "included_pairs"
        path_counts[scope + "_all_paths"] += len(paths)
        path_counts[scope + "_direct_paths"] += direct
        path_counts[scope + "_multihop_paths"] += len(paths) - direct
        case_rows.append({"case_id": cid, "name": case["name"], "included": not control,
                          "returned_paths": len(paths), "direct_paths": direct, "multihop_paths": len(paths)-direct,
                          "all_endpoints_normalized": all(norm.get(i) is not None for i in endpoints),
                          "all_expected_intermediates_normalized": not null_expected,
                          "unresolved_expected_ids": sorted(null_expected),
                          "any_singleton_passed": any(results[a["id"]]["status"] == "PASSED" for a in case["test_assets"] if provenance["assets"][a["id"]]["kind"] == "singleton")})
        asset_by_set = {}
        for asset in case["test_assets"]:
            kind = provenance["assets"][asset["id"]]["kind"]
            if kind == "endpoint_control":
                continue
            original = frozenset(i for node in asset["path_nodes"] for i in node["ids"])
            effective = merge_expected_nodes([[mapping["normalized_curies"].get(i, i) for i in n["ids"]] for n in asset["path_nodes"]])
            endpoint_matches = sorted(set().union(*effective) & endpoint_nodes) if effective else []
            row = {"case_id": cid, "case_name": case["name"], "asset_id": asset["id"], "kind": kind,
                   "all_expected_ids_normalized": all(norm.get(i) is not None for i in original),
                   "all_endpoint_ids_normalized": all(norm.get(i) is not None for i in endpoints),
                   "required_nodes": asset["minimum_required_path_nodes"],
                   "normalized_node_groups": len(effective),
                   "normalization_collapse_below_requirement": len(effective) < asset["minimum_required_path_nodes"],
                   "expected_node_matching_endpoint": bool(endpoint_matches),
                   "expected_endpoint_matches": endpoint_matches,
                   "status": results[asset["id"]]["status"]}
            asset_rows.append(row)
            asset_by_set[(kind, original)] = row
        for (pair, rid, branch), sequence in branches.items():
            if pair != cid or len(sequence) == 2:
                continue
            ids = frozenset(provenance["namespace_spellings"][i] for i in sequence[1:-1])
            asset = asset_by_set[("singleton" if len(ids) == 1 else "all_intermediates", ids)]
            reference_rows.append({"case_id": cid, "reference_id": rid, "branch": branch,
                                   "intermediates": len(sequence)-2, "asset_id": asset["asset_id"],
                                   "all_intermediates_normalized": asset["all_expected_ids_normalized"], "status": asset["status"]})
    assert all(len(s) == 1 for s in id_states.values()), "Normalization changed between cases"
    nulls = {i for i, states in id_states.items() if states == {"null"}}
    grouped = {}
    for kind in ("singleton", "all_intermediates"):
        for resolved in (True, False):
            subset = [r for r in asset_rows if r["kind"] == kind and r["all_expected_ids_normalized"] == resolved]
            grouped[f"{kind}_{'fully_normalized' if resolved else 'has_unresolved_id'}"] = {"checks": len(subset), "statuses": dict(Counter(r["status"] for r in subset))}
    selected = [c for c in case_rows if c["included"]]
    distinct_combined = [r for r in asset_rows if r["kind"] == "all_intermediates" and not r["expected_node_matching_endpoint"] and not r["normalization_collapse_below_requirement"]]
    normalized_distinct = [r for r in distinct_combined if r["all_expected_ids_normalized"] and r["all_endpoint_ids_normalized"]]
    stats = {
        "statistics_code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cohort": {"selected_pairs": len(case_rows), "main_pairs": len(selected), "source_records": len({k[1] for k in branches}),
                   "distinct_drug_ids": len(drug_ids), "distinct_disease_ids": len(disease_ids),
                   "distinct_reference_node_sequences": len(branches), "direct_references": len(branches)-len(reference_rows), "multihop_references": len(reference_rows),
                   "reference_intermediate_count_distribution": dict(sorted(Counter(len(v)-2 for v in branches.values()).items()))},
        "returned_paths": dict(path_counts), "main_returned_path_intermediate_count_distribution": dict(sorted(path_intermediates.items())),
        "query_path_count_distribution": dict(sorted(Counter(c["returned_paths"] for c in case_rows).items())),
        "normalization": {"unique_submitted_ids": len(id_states), "resolved_ids": len(id_states)-len(nulls), "unresolved_ids": len(nulls),
                          "distinct_endpoint_ids": len(endpoint_ids), "unresolved_endpoint_ids": sorted(endpoint_ids & nulls),
                          "endpoint_positions_resolved": endpoint_positions_resolved,
                          "distinct_expected_intermediate_ids": len(intermediate_ids), "unresolved_intermediate_ids": sorted(intermediate_ids & nulls),
                          "main_cases_all_expected_intermediates_normalized": sum(c["all_expected_intermediates_normalized"] for c in selected),
                          "main_cases_with_unresolved_intermediates": sum(not c["all_expected_intermediates_normalized"] for c in selected),
                          "multihop_references_all_intermediates_normalized": sum(r["all_intermediates_normalized"] for r in reference_rows),
                          "multihop_references_with_unresolved_intermediates": sum(not r["all_intermediates_normalized"] for r in reference_rows),
                          "checks_by_normalization": grouped,
                          "checks_collapsed_below_required_node_count": [r["asset_id"] for r in asset_rows if r["normalization_collapse_below_requirement"]],
                          "checks_with_expected_node_matching_endpoint": [r["asset_id"] for r in asset_rows if r["expected_node_matching_endpoint"]]},
        "recovery": {"main_cases_with_any_singleton_pass": sum(c["any_singleton_passed"] for c in selected),
                     "distinct_intermediate_combined_checks": {"checks": len(distinct_combined), "statuses": dict(Counter(r["status"] for r in distinct_combined))},
                     "fully_normalized_distinct_combined_checks": {"checks": len(normalized_distinct), "statuses": dict(Counter(r["status"] for r in normalized_distinct))},
                     "multihop_reference_statuses": dict(Counter(r["status"] for r in reference_rows)),
                     "one_intermediate_reference_statuses": dict(Counter(r["status"] for r in reference_rows if r["intermediates"] == 1)),
                     "two_or_more_intermediate_reference_statuses": dict(Counter(r["status"] for r in reference_rows if r["intermediates"] > 1))},
    }
    (directory / "statistics.json").write_text(json.dumps(stats, indent=2) + "\n")
    (directory / "statistics.md").write_text(render_report(stats))
    for filename, rows in (("case_statistics.csv", case_rows), ("reference_statistics.csv", reference_rows), ("asset_normalization_statistics.csv", asset_rows), ("normalization_collisions.csv", [r for r in asset_rows if r["expected_node_matching_endpoint"]])):
        with (directory / filename).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else list(asset_rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
