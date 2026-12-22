# Protocol and interpretation

- **DrugMechDB:** `SuLab/DrugMechDB@aef224217071216748740c10faeb6db8e3f15901`; frozen source SHA-256 `fbfa601035d462b4d70b4ffe1b475235473cf6a4ea1e9e4ef81e3921e849b23a`.
- **Evaluator:** `TranslatorSRI/TestHarness@1e5f7268305fcb08e550b9f4c2153c2ad6e471af` (0.13.0), TRAPI 2.0.0.
- **Sampling:** seed 20261221, 100 pairs sampled uniformly without replacement from 1,586 eligible source pairs. All qualifying three-intermediate references for each selected pair are included: 157 paths from 104 source records. No replacement based on normalization, graph membership, or recovery.
- **Assets:** 360 deduplicated (query, expected intermediate ID) singleton checks; 157 all-three checks. These are generated DrugMechDB assets evaluated by the official machinery. They are not the original official 79-asset cohort, whose combined minimum-node requirements differ.
- **Normalization:** canonical namespace spelling, then official Node Normalizer with `conflate=true` and `drug_chemical_conflate=true`. Use preferred IDs; null retains the submitted ID. No equivalent-ID search expansion or graph-specific remapping is applied in the benchmark.
- **Targets:** `https://shepherd.ci.transltr.io/aragorn/query` and `https://shepherd.ci.transltr.io/arax/query`, target labels `shepherd-aragorn` and `shepherd-arax`. The latter routes to Shepherd's ARAX Pathfinder worker; response logs identify catrax-pathfinder 3.1.0. This is not a benchmark of the legacy remote ARAX service.
- **Execution:** four disjoint groups of 25, one query shared by all assets of each case. No retries were required in either frozen run. No normalization-map differences or query-body differences were found between runs.
- **Official pass:** at least the required number of expected-node groups occurs within one returned path's edge-node union. Extra nodes and any order are allowed. The metric does not verify edge predicates, direction, causal correctness, or an ordered mechanism.
- **NDCG@500:** reciprocal `log2(first qualifying rank + 1)`, zero if no qualifying path in the top 500. Official path ranks remain intact. ARAGORN returned 95 direct entries; ARAX returned none. All 157 reference paths are multihop.
- **Distinct-node recovery:** count distinct submitted intermediate IDs, before preferred-ID merges, recovered in at least one query where expected. Repeated hits in multiple queries count once. Recovery percentage uses successfully normalized IDs as denominator, including graph-absent IDs.
- **Source node types:** original DrugMechDB labels, not Node Normalizer's resulting category. `MESH:D012338` has two source labels and is counted once in a separate mixed-type row.
- **Collision correction:** `length-014`, fludrocortisone acetate–congenital adrenal hyperplasia, has drug and expected intermediate `MESH:D005438` both mapped to `CHEBI:50885`. The official metric counts the endpoint. Adjusted singleton/unique counts exclude that hit; adjusted combined comparisons exclude its one asset. Original scores remain available.

## Denominators

100 pairs use 87 distinct drug input IDs and 83 distinct disease input IDs. The 240 expected intermediate input IDs add to 410 distinct submitted IDs overall. Of these, 388 successfully normalize to 384 preferred IDs. Among intermediates alone, 219/240 normalize and 202 effective keys are present in the separately audited full graph.

The 360 singleton checks count (pair, intermediate) combinations; the 240 distinct IDs count each intermediate once across all pairs; the 157 references count expected three-intermediate sets. These denominators answer different questions.

## Graph audit limits

The local full tier-0 snapshot matched current Retriever CI release 1.0.2, build 388d8fe696cb, Babel 2026jul22 and Biolink 4.4.4 at audit time. All 1,766,267 node records and their aliases were scanned; direct properties were compared with live Retriever. The 17 normalized-but-absent intermediate IDs had no match under saved equivalents; another 21 intermediate IDs were unresolved and absent under fallback keys.

Among 157 references, 44 have a missing effective key, one has an identity collision, and 112 have five distinct nodes present. Nine have a connecting four-edge chain in some intermediate order, using either edge direction and any predicate except subclass/superclass links. Endpoint subclass inference was not modeled. ARAX recovered one of these nine; ARAGORN recovered none.

Full graph connectivity does not prove search-graph eligibility. ARAGORN responses record release 1.0.2, not its build hash; ARAX responses do not record a graph release. No pre-ranking candidates or exact deployed model bundles were captured. The comparison cannot assign misses specifically to search, ranking, hydration, or graph preparation, nor establish stability across repeated runs.
