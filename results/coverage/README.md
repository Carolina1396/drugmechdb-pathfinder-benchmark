# Graph coverage audit — December 21, 2026

Normalization success is not graph membership. The frozen benchmark's 388 successfully normalized source IDs map to 384 distinct preferred IDs. Only 367 of those preferred IDs are direct node keys in the audited full tier-0 graph.

## Evidence and scope

The local graph `.local/baseline/graph/gandalf_mmap_v1.0.2_v2.2.1` matches Retriever CI metadata before and after this audit: release `1.0.2`, build `388d8fe696cb`, Babel `2026jul22`, Biolink `4.4.4`. All 1,766,267 node property records were scanned, including equivalent-identifier attributes. Direct node keys were also checked against live Retriever rehydration; names and categories agreed for every present requested key, and no locally absent key acquired populated CI properties. Rehydration echoes unknown keys as placeholders, so response-key presence alone was not treated as evidence.

The benchmark responses record release `1.0.2`, but not its build hash. This verifies the current CI full graph; it does not retrospectively prove the exact build at benchmark execution or establish membership in Pathfinder's separate compact search graph.

## Identifier coverage

Counts below use distinct submitted identifiers, before preferred-ID merges.

| Role | Submitted IDs | Normalized | Effective ID present in full graph |
|---|---:|---:|---:|
| Drug endpoints | 87 | 86 | 86 |
| Disease endpoints | 83 | 83 | 83 |
| Expected intermediates | 240 | 219 | 202 |
| Total | 410 | 388 | 371 |

Of the 388 normalized source IDs, 371 map to present keys and 17 map to absent keys. The 17 missing IDs are all expected intermediates. None matched another graph node through the saved Node Normalizer equivalences or the graph's equivalent identifiers. All 22 unresolved input IDs are also absent under their fallback keys. Thus 38/240 expected intermediate input IDs lack direct graph coverage: 17 normalized and 21 unresolved.

The preferred-ID denominator is different: **367/384 unique preferred IDs present, 17 absent**. Do not describe 371 as a number of unique graph nodes.

See [all 410 identifier checks](node-coverage.csv), [JSON with alias candidates](node-coverage.json), and [summary](summary.json).

## Reference connectivity

These are diagnostics for the existing 157 all-three checks; no assets or official results were changed.

| Disjoint reference category | Count |
|---|---:|
| At least one effective node key absent | 44 |
| All keys present, but an endpoint/intermediate identity collision | 1 |
| Five distinct nodes present, no connecting four-edge chain found in any intermediate order | 103 |
| Five distinct nodes present and a connecting four-edge chain found | 9 |
| Total | 157 |

The 44 references with missing nodes affect 31 of the 100 queries; this does not mean those queries cannot pass other assets. Of the 112 references with five distinct nodes present, six have every adjacent link in the source reference order. Another three connect in a different intermediate order, giving nine eligible under the official order-insensitive node-presence interpretation. All nine combined checks failed in the saved final responses (eight unique queries).

Connectivity here permits either edge direction and any predicate except `biolink:subclass_of` and `biolink:superclass_of`. It does not verify biological relation correctness, qualifiers, negation, or endpoint subclass-inference expansion. Consequently, the 103 references without a direct chain are **not** proof that Pathfinder cannot construct an inferred path.

The nine connected references are assets `length-023-001`, `length-025-002`, `length-046-001`, `length-052-001`, `length-061-001`, `length-082-001`, `length-082-002`, `length-083-001`, and `length-086-001`. [Per-reference evidence and witness paths](reference-coverage.json) and [supporting direct links](direct-nonontology-links.json) are saved.

## Separating search from ranking

The nine connected misses are candidates for pipeline diagnosis, not demonstrated ranking failures. For the same deployed graph/model build, record:

1. Membership of all five nodes and required connections in the compact Pathfinder search graph.
2. Candidate paths emitted by search, before scoring, including termination/cap information.
3. Scores and ranks before the top-500 filter, and paths surviving rehydration.

A missing full-graph node is a coverage/identifier issue for this asset. A full-graph chain absent from the compact graph is a graph-preparation issue. An eligible chain absent from generated candidates is a search miss. A qualifying generated candidate ranked below the cutoff is a ranking/cutoff miss. A retained candidate lost during hydration is a later pipeline issue. The saved final responses alone cannot distinguish the last stages.

## Reproduction

Run `official-suite/audit_graph_coverage.py` with `--run` pointing to `runs/ci/20261221T181335Z`, `--graph` pointing to the local graph above, and `--output` pointing to a new directory. It requires Python packages `numpy`, `msgpack`, and `lmdb`, plus read-only access to Retriever CI metadata and rehydration. This directory retains the executed script, HTTP requests/responses and response hashes, graph identity, complete node-scan count, and derived tables. The benchmark is not rerun.
