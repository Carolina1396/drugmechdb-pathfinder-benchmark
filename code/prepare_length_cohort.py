"""Sample DrugMechDB pairs by reference length, before normalization or querying."""
import argparse
import gzip
import copy
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from prepare import ROOT, EXPERIMENT, branches, canonical, write


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--min-intermediates", type=int, default=3)
    parser.add_argument("--max-intermediates", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261221)
    parser.add_argument("--size", type=int, default=100)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assert 1 <= args.min_intermediates <= args.max_intermediates <= 3
    source = EXPERIMENT / "inputs/source/indication_paths.json.gz"
    origin = json.loads((source.parent / "provenance.json").read_text())
    source_bytes = gzip.decompress(source.read_bytes())
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    assert source_hash == origin["sha256"]
    records = json.loads(source_bytes)
    eligible, all_lengths = defaultdict(list), Counter()
    for record in records:
        graph = record["graph"]
        key = (graph.get("drugbank") or graph.get("drug_mesh"), graph["disease_mesh"])
        for index, sequence in enumerate(branches(record), 1):
            n = len(sequence) - 2
            all_lengths[n] += 1
            if args.min_intermediates <= n <= args.max_intermediates:
                assert len(set(map(canonical, sequence[1:-1]))) == n
                eligible[key].append({"reference_id": graph["_id"], "branch": index,
                                      "source_node_sequence": sequence, "drug": graph["drug"], "disease": graph["disease"]})
    population = sorted(eligible)
    selected = random.Random(args.seed).sample(population, args.size)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    (output / "assets").mkdir()
    template_path = EXPERIMENT / "inputs/local_pathfinder.json"
    template = json.loads(template_path.read_text())
    case_template = next(iter(template["test_cases"].values()))
    asset_template = case_template["test_assets"][0]
    suite_id = f"drugmechdb_{args.min_intermediates}to{args.max_intermediates}_intermediates_{args.size}"
    suite = copy.deepcopy(template)
    suite.update(id=suite_id, name=suite_id, description="DrugMechDB length-qualified Pathfinder checks", test_cases={})
    suite["test_metadata"].update(id=suite_id, description=suite["description"], test_source=None, test_reference=origin["source_url"])
    provenance, spellings, cohort, refs = {}, {}, [], []
    for number, pair in enumerate(selected, 1):
        pid = f"length-{number:03d}"
        references = eligible[pair]
        first = references[0]
        expected = defaultdict(list)
        for ref in references:
            evidence = {k: ref[k] for k in ("reference_id", "branch", "source_node_sequence")}
            refs.append({"pair_id": pid, **evidence})
            for curie in ref["source_node_sequence"]:
                spellings[curie] = canonical(curie)
            nodes = tuple(sorted(map(canonical, ref["source_node_sequence"][1:-1])))
            for node in nodes:
                expected[("singleton", (node,))].append(evidence)
            if len(nodes) > 1:
                expected[("all_intermediates", nodes)].append(evidence)
        case = copy.deepcopy(case_template)
        case.update(id=pid, name=f"{first['drug']} — {first['disease']}", description=suite["description"], test_assets=[])
        for index, ((kind, nodes), evidence) in enumerate(sorted(expected.items()), 1):
            aid = f"{pid}-{index:03d}"
            asset = copy.deepcopy(asset_template)
            asset.update(id=aid, name=f"{pid}: {kind}: {', '.join(nodes)}", description="Expected nodes on one returned path; order and predicates are not checked.",
                         source_input_id=canonical(pair[0]), source_input_name=first["drug"],
                         target_input_id=canonical(pair[1]), target_input_name=first["disease"],
                         path_nodes=[{"ids": [n], "name": n} for n in nodes], minimum_required_path_nodes=len(nodes))
            case["test_assets"].append(asset)
            provenance[aid] = {"pair_id": pid, "kind": kind, "references": evidence}
        suite["test_cases"][pid] = case
        for endpoint in pair:
            spellings[endpoint] = canonical(endpoint)
        cohort.append({"pair_id": pid, "source_drug_key": pair[0], "disease_mesh": pair[1],
                       "drug": first["drug"], "disease": first["disease"],
                       "eligible_reference_count": len(references), "reference_ids": sorted({r["reference_id"] for r in references})})
    policy = {"min_intermediates": args.min_intermediates, "max_intermediates": args.max_intermediates,
              "selection": "Uniform sample without replacement of sorted source-identifier pairs with at least one qualifying reference. Include all qualifying references for selected pairs; exclude all other lengths.",
              "normalization_filter": False, "graph_membership_filter": False, "replacement_of_unresolved_pairs": False,
              "direct_references_included": False, "seed": args.seed, "population_pairs": len(population),
              "population_qualifying_references": sum(map(len, eligible.values())), "selected_pairs": len(cohort), "selected_references": len(refs)}
    write(output / "assets" / f"{suite_id}.json", suite)
    write(output / "assets/provenance.json", {"inputs": {"source": origin, "template_sha256": hashlib.sha256(template_path.read_bytes()).hexdigest()},
          "cohort_size": len(cohort), "cohort_policy": policy, "namespace_spellings": spellings, "assets": provenance, "direct_references": []})
    write(output / "selection.json", {**policy, "source": origin, "source_reference_length_distribution": dict(sorted(all_lengths.items())),
                                      "population_sha256": hashlib.sha256(json.dumps(population, separators=(",", ":")).encode()).hexdigest()})
    write(output / "population.json", population)
    write(output / "cohort.json", cohort)
    write(output / "references.json", refs)
    print(json.dumps({**policy, "asset_counts": dict(Counter(v["kind"] for v in provenance.values())),
                      "distinct_drugs": len({p[0] for p in selected}), "distinct_diseases": len({p[1] for p in selected}), "output": str(output)}, indent=2))


if __name__ == "__main__":
    main()
