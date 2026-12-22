"""Select official case reports after explicitly retrying normalization failures.

No metric calculation here. All original runs remain untouched. Raw response
directories are linked, avoiding duplicate copies of the large evidence files.
"""
import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def requested_ids(case):
    return frozenset(curie for asset in case["test_assets"]
                     for curie in [asset["source_input_id"], asset["target_input_id"],
                                   *(i for node in asset["path_nodes"] for i in node["ids"])])


def normalizations(run, suite):
    by_ids = {requested_ids(c): cid for cid, c in suite["test_cases"].items()}
    assert len(by_ids) == len(suite["test_cases"]), "Ambiguous normalization request sets"
    found = {}
    for path in (run / "normalization").glob("*.json"):
        payload = read(path)
        cid = by_ids[frozenset(payload["request"]["curies"])]
        assert cid not in found, cid
        found[cid] = path
    assert set(found) == set(suite["test_cases"])
    return found
