"""Build official TestHarness assets from the frozen, unfiltered 100-pair sample.

Standard library only. No graph mapping, service calls, or metric implementation.
"""
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPERIMENT = ROOT.parent
PREFIXES = {"UniProt": "UniProtKB", "taxonomy": "NCBITaxon",
            "reactome": "REACT", "DB": "DRUGBANK", "Pfam": "PFAM"}


def canonical(curie):
    prefix, local = curie.split(":", 1)
    return PREFIXES.get(prefix, prefix) + ":" + local


def endpoints(record):
    node_ids = {n["id"] for n in record["nodes"]}
    candidates = {record["graph"].get("drug_mesh"), record["graph"].get("drugbank")} & node_ids
    assert len(candidates) == 1, record["graph"]
    return (next(iter(candidates)), record["graph"]["disease_mesh"])


def branches(record):
    source, target = endpoints(record)
    adjacency = {}
    for edge in record["links"]:
        adjacency.setdefault(edge["source"], set()).add(edge["target"])

    def walk(path):
        if path[-1] == target:
            yield path
        else:
            for node in sorted(adjacency.get(path[-1], ())):
                if node not in path:
                    yield from walk([*path, node])

    return list(walk([source]))


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")
