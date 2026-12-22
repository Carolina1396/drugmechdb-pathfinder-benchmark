"""Audit frozen benchmark IDs against a read-only full KG and live CI metadata.

This does not assume the full KG equals Pathfinder's search backbone, nor
infer ranking failures from final top-500 responses. No Pathfinder queries.
"""
import argparse
import csv
import hashlib
import itertools
import json
import pickle
import shutil
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import lmdb
import msgpack
import numpy as np


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def table(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class PlainMetadata(pickle.Unpickler):
    def find_class(self, module, name):
        raise pickle.UnpicklingError(f"Metadata must contain plain values: {module}.{name}")


def metadata_identity(metadata):
    return {k: metadata.get(k) for k in ("version", "translator:buildVersion", "translator:babelVersion", "translator:biolinkVersion")}


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run, graph, output = args.run.resolve(), args.graph.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    shutil.copy2(__file__, output / "audit_graph_coverage.py")
    requests = []

    def fetch(name, url, payload=None):
        if payload is not None:
            write(output / f"{name}.request.json", payload)
        request = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        started = time.monotonic()
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read()
            (output / f"{name}.response.json").write_bytes(raw)
            requests.append({"name": name, "url": url, "status": response.status, "sha256": hashlib.sha256(raw).hexdigest(),
                             "time_utc": datetime.now(timezone.utc).isoformat(), "elapsed_seconds": time.monotonic()-started})
            write(output / "requests.json", requests)
        return json.loads(raw)

    ci_metadata = fetch("ci-metadata-before", "https://retriever.ci.transltr.io/metadata/tier_0")
    local_metadata = read(graph / "graph-metadata.json")
    local_identity, ci_identity = metadata_identity(local_metadata), metadata_identity(ci_metadata)
    write(output / "graph-identity.json", {"local": local_identity, "live_ci": ci_identity,
          "local_metadata_sha256": hashlib.sha256((graph / "graph-metadata.json").read_bytes()).hexdigest()})
    assert local_identity == ci_identity, "Local graph and live CI build differ; do not attribute local coverage to CI"
    print("Local graph and current CI metadata agree:", local_identity, flush=True)
    suite, provenance = read(run / "suite.json"), read(run / "asset-provenance.json")
    normalized, aliases, input_roles = {}, {}, defaultdict(set)
    for path in (run / "normalization").glob("*.json"):
        response = read(path)
        assert response["status_code"] == 200
        for curie, node in response["response"].items():
            preferred = node["id"]["identifier"] if node else None
            assert curie not in normalized or normalized[curie] == preferred
            normalized[curie] = preferred
            aliases[curie] = {curie, *(i["identifier"] for i in node.get("equivalent_identifiers", []) )} if node else {curie}
            if preferred:
                aliases[curie].add(preferred)
    for case in suite["test_cases"].values():
        first = case["test_assets"][0]
        input_roles[first["source_input_id"]].add("drug")
        input_roles[first["target_input_id"]].add("disease")
        for asset in case["test_assets"]:
            for node in asset["path_nodes"]:
                for curie in node["ids"]:
                    input_roles[curie].add("intermediate")
    env = lmdb.open(str(graph / "node_store.lmdb"), readonly=True, lock=False, max_dbs=3, readahead=True)
    ids_db, reverse_db, props_db = (env.open_db(name, create=False) for name in (b"id_to_idx", b"idx_to_id", b"properties"))
    effective = {curie: preferred or curie for curie, preferred in normalized.items()}
    effective_ids = set(effective.values())
    indices, direct_properties = {}, {}
    with env.begin() as txn:
        for curie in sorted(effective_ids):
            index = txn.get(curie.encode(), db=ids_db)
            if index is not None:
                indices[curie] = int.from_bytes(index, "big")
                direct_properties[curie] = msgpack.unpackb(txn.get(index, db=props_db), raw=False)
    alias_inputs = defaultdict(set)
    for curie, values in aliases.items():
        for value in values:
            alias_inputs[value].add(curie)
    candidates, preferred_aliases, matched_properties = defaultdict(set), defaultdict(set), {}
    alias_keys = set(alias_inputs)
    preferred_inputs = defaultdict(set)
    for curie, value in effective.items():
        preferred_inputs[value].add(curie)
    started = time.monotonic()
    with env.begin() as txn:
        expected_nodes = txn.stat(db=props_db)["entries"]
        scanned = 0
        for index, blob in txn.cursor(db=props_db):
            scanned += 1
            node = msgpack.unpackb(blob, raw=False)
            node_id = txn.get(index, db=reverse_db).decode()
            equivalents = {node_id}
            for attribute in node.get("attributes", []):
                if attribute.get("attribute_type_id") == "biolink:equivalent_identifiers":
                    value = attribute.get("value", [])
                    equivalents.update(value if isinstance(value, list) else [value])
            overlap = equivalents & alias_keys
            if overlap:
                matched_properties[node_id] = node
                for identifier in overlap:
                    for source in alias_inputs[identifier]:
                        candidates[source].add(node_id)
                    for source in preferred_inputs.get(identifier, ()):
                        preferred_aliases[source].add(node_id)
            if scanned % 500000 == 0:
                print(f"Scanned {scanned}/{expected_nodes} full-KG node records", flush=True)
    assert scanned == expected_nodes
    write(output / "scan.json", {"complete": True, "nodes_scanned": scanned, "seconds": time.monotonic()-started})
    write(output / "local-matched-node-properties.json", matched_properties)
    # Rehydration keeps unknown keys as placeholders. Only actual populated
    # properties are positive evidence; local index absence is checked above.
    live_ids = sorted(effective_ids | set(matched_properties))
    live_nodes = {}
    for number, offset in enumerate(range(0, len(live_ids), 250), 1):
        batch = live_ids[offset:offset+250]
        payload = {"message": {"knowledge_graph": {"nodes": {i: {} for i in batch}, "edges": {}}}, "parameters": {"rehydrate": True, "tier": 0}}
        response = fetch(f"ci-nodes-{number}", "https://retriever.ci.transltr.io/rehydrate", payload)
        live_nodes.update(response["message"]["knowledge_graph"]["nodes"])
    rows = []
    for curie in sorted(normalized):
        key = effective[curie]
        stored, live = direct_properties.get(key), live_nodes.get(key, {})
        live_populated = bool(live.get("name") or live.get("attributes") or set(live.get("categories", [])) - {"biolink:NamedThing"})
        exact_agreement = bool(stored) and stored.get("name") == live.get("name") and set(stored.get("categories", [])) == set(live.get("categories", []))
        rows.append({"source_id": curie, "roles": ";".join(sorted(input_roles[curie])), "normalized": normalized[curie] is not None,
                     "effective_id": key, "direct_graph_key_present": key in indices, "local_name": (stored or {}).get("name", ""),
                     "ci_properties_populated": live_populated, "ci_name_categories_agree_with_local": exact_agreement,
                     "preferred_id_graph_alias_candidates": sorted(preferred_aliases[curie]),
                     "any_saved_normalizer_identifier_candidates": sorted(candidates[curie])})
    table(output / "node-coverage.csv", rows)
    write(output / "node-coverage.json", rows)
    with (graph / "metadata.pkl").open("rb") as stream:
        metadata = PlainMetadata(stream).load()
    predicate_ids = {v: k for k, v in metadata["predicate_to_idx"].items()}
    ontology = {"biolink:subclass_of", "biolink:superclass_of"}
    ontology_codes = [k for k, v in predicate_ids.items() if v in ontology]
    fwd_offsets, fwd_targets, fwd_predicates = [np.load(graph / f"{name}.npy", mmap_mode="r") for name in ("fwd_offsets", "fwd_targets", "fwd_predicates")]
    references, wanted = {}, defaultdict(set)
    for aid, info in provenance["assets"].items():
        if info["kind"] != "all_intermediates":
            continue
        case = suite["test_cases"][info["pair_id"]]
        first = case["test_assets"][0]
        for ref in info["references"]:
            inputs = [first["source_input_id"], *[provenance["namespace_spellings"][i] for i in ref["source_node_sequence"][1:-1]], first["target_input_id"]]
            nodes = [effective[i] for i in inputs]
            key = (info["pair_id"], ref["reference_id"], ref["branch"])
            references[key] = {"asset_id": aid, "inputs": inputs, "nodes": nodes}
            for a, b in itertools.combinations(nodes, 2):
                if a != b and a in indices and b in indices:
                    wanted[a].add(b)
                    wanted[b].add(a)
    links = {}
    for a, others in wanted.items():
        lo, hi = int(fwd_offsets[indices[a]]), int(fwd_offsets[indices[a]+1])
        targets, predicates = fwd_targets[lo:hi], fwd_predicates[lo:hi]
        selected = np.isin(targets, [indices[b] for b in others]) & ~np.isin(predicates, ontology_codes)
        for b in others:
            codes = predicates[selected & (targets == indices[b])]
            if len(codes):
                links[(a,b)] = {"edge_count": len(codes), "predicates": sorted({predicate_ids[int(code)] for code in codes})}
    pair_rows = [{"subject": a, "object": b, **v} for (a,b),v in sorted(links.items())]
    write(output / "direct-nonontology-links.json", pair_rows)
    official = {r["asset_id"]: r for r in csv.DictReader((run / "asset_summary.csv").open())}
    reference_rows = []
    for (cid,rid,branch), data in references.items():
        nodes = data["nodes"]
        missing = [n for n in nodes if n not in indices]
        collapsed = len(set(nodes)) != len(nodes)
        connected = lambda a,b: (a,b) in links or (b,a) in links
        ordered = not missing and not collapsed and all(connected(a,b) for a,b in zip(nodes,nodes[1:]))
        witness = None
        if not missing and not collapsed:
            for middle in itertools.permutations(nodes[1:-1]):
                path = [nodes[0], *middle, nodes[-1]]
                if all(connected(a,b) for a,b in zip(path,path[1:])):
                    witness = path
                    break
        reference_rows.append({"case_id":cid,"reference_id":rid,"branch":branch,"asset_id":data["asset_id"],
            "all_ids_normalized":all(normalized[i] is not None for i in data["inputs"]),"identity_collapsed":collapsed,
            "all_direct_node_keys_present":not missing,"missing_node_keys":missing,
            "reference_order_direct_links_present":ordered,"any_order_direct_links_present":witness is not None,
            "any_order_witness":witness,"effective_reference_sequence":nodes,"official_status":official[data["asset_id"]]["status"]})
    table(output / "reference-coverage.csv", reference_rows)
    write(output / "reference-coverage.json", reference_rows)
    ci_after = fetch("ci-metadata-after", "https://retriever.ci.transltr.io/metadata/tier_0")
    assert metadata_identity(ci_after) == ci_identity, "CI graph identity changed during audit"
    resolved = [r for r in rows if r["normalized"]]
    coverage = {"time_utc":datetime.now(timezone.utc).isoformat(),"graph_identity":ci_identity,
      "benchmark_graph_releases": sorted({json.loads(r["data_releases"]).get("infores:dogpark-tier0") for r in csv.DictReader((run / "query_summary.csv").open())}),
      "successful_normalizer_inputs":len(resolved),"distinct_preferred_ids":len({r["effective_id"] for r in resolved}),
      "normalized_inputs_direct_graph_key_present":sum(r["direct_graph_key_present"] for r in resolved),
      "preferred_ids_direct_graph_key_present":len({r["effective_id"] for r in resolved if r["direct_graph_key_present"]}),
      "normalized_inputs_no_direct_key_but_preferred_id_in_graph_equivalences":sum(not r["direct_graph_key_present"] and bool(r["preferred_id_graph_alias_candidates"]) for r in resolved),
      "normalized_inputs_no_direct_key_but_some_saved_identifier_matches":sum(not r["direct_graph_key_present"] and bool(r["any_saved_normalizer_identifier_candidates"]) for r in resolved),
      "normalized_inputs_no_match_under_saved_identifiers":sum(not r["any_saved_normalizer_identifier_candidates"] for r in resolved),
      "direct_key_ci_property_disagreements":[r["effective_id"] for r in rows if r["direct_graph_key_present"] and not r["ci_name_categories_agree_with_local"]],
      "absent_key_with_populated_ci_properties":[r["effective_id"] for r in rows if not r["direct_graph_key_present"] and r["ci_properties_populated"]],
      "reference_counts":{"total":len(reference_rows),"collapsed_identity":sum(r["identity_collapsed"] for r in reference_rows),
         "missing_direct_node_key":sum(not r["all_direct_node_keys_present"] for r in reference_rows),
         "all_nodes_present_and_distinct":sum(r["all_direct_node_keys_present"] and not r["identity_collapsed"] for r in reference_rows),
         "reference_order_direct_links_present":sum(r["reference_order_direct_links_present"] for r in reference_rows),
         "some_order_direct_links_present":sum(r["any_order_direct_links_present"] for r in reference_rows),
         "official_statuses_for_some_order_present":dict(Counter(r["official_status"] for r in reference_rows if r["any_order_direct_links_present"]))},
      "limits":["Full tier-0 KG, not verified membership in the deployed Pathfinder search backbone.",
                "Direct non-ontology edges, either direction, any predicate; no predicate/qualifier/negation correctness test or endpoint subclass-inference expansion.",
                "Benchmark responses record graph release; live build identity is verified now, not retrospectively proven for the benchmark instant.",
                "No pre-ranking candidate list or per-candidate model scores: retrieval and ranking misses cannot yet be separated."]}
    write(output / "summary.json", coverage)
    print(json.dumps(coverage,indent=2))


if __name__ == "__main__":
    main()
