# DrugMechDB Pathfinder benchmark

Reproducible comparison of **Shepherd ARAGORN and ARAX Pathfinder**.  The frozen sample has **100 unique drug–disease pairs**, **157 reference paths with exactly three intermediates**, **240 distinct expected intermediate IDs**, and **517 checks** (360 singleton and 157 all-three). Selection precedes normalization, graph lookup, and query outcomes.


## Reproduce the frozen results offline

Requires **Python 3.11+**, approximately 2–3 GB of free space, and several minutes. Uses only the Python standard library; it makes no network requests and installs nothing.

From this directory:

```sh
python3 reproduce.py
```

The command verifies the checksums, recreates the cohort from pinned DrugMechDB source and seed, unpacks both evidence archives, and recalculates **all  asset outcomes, first-match ranks, NDCG, endpoint-collision corrections, and distinct-node recovery by source type**. It checks these against the saved official reports. It also verifies identical query bodies and normalization mappings between services.

Outputs go to ignored `work/replay/`. To repeat without overwriting evidence:

```sh
python3 reproduce.py --output work/replay-second
```

This reproduces evaluation of the saved responses. It does not rerun path generation or reconstruct the full graph. The evaluator's pure functions are executed unchanged from bundled upstream source; the wrapper's assertions, grouping, and collision diagnostics are separate from the official metrics.

## Run a fresh live evaluation

Live service results can change with graph, model, software, or Node Normalizer updates. These commands reproduce the **protocol**, not guaranteed identical paths. Both endpoints must be reachable. They submit 100 queries per service, four at a time, with cache bypass enabled by the official CI harness. Reports stay local; no Slack or radiator publication is performed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
git clone https://github.com/TranslatorSRI/TestHarness.git work/TestHarness
git -C work/TestHarness checkout 1e5f7268305fcb08e550b9f4c2153c2ad6e471af
.venv/bin/python -m pip install --no-deps -e work/TestHarness

.venv/bin/python code/run_parallel.py \
  --harness work/TestHarness \
  --suite inputs/cohort/assets/drugmechdb_3to3_intermediates_100.json \
  --output-root work/live/aragorn --target shepherd-aragorn --shards 4

.venv/bin/python code/run_parallel.py \
  --harness work/TestHarness \
  --suite inputs/cohort/assets/drugmechdb_3to3_intermediates_100.json \
  --output-root work/live/arax --target shepherd-arax --shards 4
```

To recreate the cohort without running any services:

```sh
python3 code/prepare_length_cohort.py --output work/new-cohort
```

## Files

| Location | Contents |
|---|---|
| `RESULTS.md`, `METHODS.md` | Findings, definitions, limitations, protocol |
| `inputs/cohort/` | Frozen selection, population, references and official-format assets |
| `inputs/source/` | Compressed pinned DrugMechDB source, provenance, CC0 license |
| `evidence/` | Full raw requests/responses, case mappings, normalization responses, original official reports in two compressed archives |
| `results/aragorn/`, `results/arax/` | Readable tables and original execution records; `original-code/` preserves run script snapshots |
| `results/coverage/` | Separate full-graph audit evidence and tables |
| `vendor/testharness/` | Unmodified pinned evaluator source and MIT license |
| `code/` | Portable preparation, live execution, statistics and audit utilities |
| `reproduce.py`, `CHECKSUMS.sha256` | Offline validation and integrity manifest |
| `requirements-lock.txt` | Dependencies for live runs and extended analysis |

Historical commands and provenance inside `results/` may mention the original machine's paths. They are evidence of execution, not setup instructions or dependencies. The portable commands above use only paths within this directory. The earlier unrestricted-length cohort and exploratory experiments are intentionally outside this package.

Graph coverage is a separate diagnostic: 219/240 expected intermediate IDs normalized, and 202 effective IDs existed in the audited full graph. Successful normalization does not guarantee graph membership. The graph audit cannot be independently rerun without its graph snapshot and live Retriever access; its saved evidence is included. It does not establish ARAX search-graph coverage or distinguish search from ranking misses.
