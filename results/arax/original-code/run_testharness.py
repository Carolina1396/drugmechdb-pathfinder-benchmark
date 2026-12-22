"""Run the upstream TestHarness CLI, additionally preserving request/response JSON.

Use with the isolated Python environment where sri-test-harness is installed.
All CLI arguments are passed unchanged. --local and --output_dir are required.
Query construction, HTTP submission, normalization and evaluation remain upstream.
"""

from test_harness.main import cli  # initializes upstream's gevent environment first

import json
import sys
from pathlib import Path

from test_harness.runner.query_runner import QueryRunner


if "--local" not in sys.argv or "--output_dir" not in sys.argv:
    raise SystemExit("Use --local and --output_dir to preserve this run locally.")
output = Path(sys.argv[sys.argv.index("--output_dir") + 1])
output.mkdir(parents=True, exist_ok=True)
upstream_run_query = QueryRunner.run_query
upstream_run_queries = QueryRunner.run_queries
active_case_id = None


def recorded_run_query(self, query_hash, message, base_url, infores):
    root = output / "case_raw" / active_case_id if active_case_id else output / "raw"
    directory = root / str(query_hash)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "request.json").write_text(json.dumps(message, indent=2) + "\n")
    result = upstream_run_query(self, query_hash, message, base_url, infores)
    (directory / "responses.json").write_text(json.dumps(result[1], indent=2) + "\n")
    return result


QueryRunner.run_query = recorded_run_query


def recorded_run_queries(self, test_case):
    global active_case_id
    active_case_id = test_case.id
    try:
        queries, normalized_curies = upstream_run_queries(self, test_case)
    finally:
        active_case_id = None
    directory = output / "cases"
    directory.mkdir(exist_ok=True)
    (directory / f"{test_case.id}.json").write_text(
        json.dumps(
            {
                "test_case_id": test_case.id,
                "query_hashes": list(queries),
                "normalized_curies": normalized_curies,
                "raw_directory": f"case_raw/{test_case.id}",
            },
            indent=2,
        ) + "\n"
    )
    return queries, normalized_curies


QueryRunner.run_queries = recorded_run_queries
cli()
