# ARAX versus ARAGORN Pathfinder — DrugMechDB, December 21, 2026

Completed live Shepherd CI evaluations using the same frozen 100 drug–disease pairs, 157 four-edge references, 360 singleton checks and 157 all-three checks. The official TestHarness commit is `1e5f7268305fcb08e550b9f4c2153c2ad6e471af`. Suite content, source provenance, all 100 request bodies, and all normalization mappings were verified identical across targets. Neither run needed transport retries.

ARAGORN: `results/aragorn/`, endpoint `https://shepherd.ci.transltr.io/aragorn/query`.

ARAX: `results/arax/`, endpoint `https://shepherd.ci.transltr.io/arax/query`. Saved responses identify `infores:arax`; worker logs report `catrax-pathfinder` version 3.1.0. This evaluates Shepherd's ARAX Pathfinder worker, not the separate legacy ARAX service.

| Measure | ARAGORN | ARAX |
|---|---:|---:|
| HTTP 200 queries | 100 | 100 |
| Queries with paths | 99 | 99 |
| Returned paths | 49500 | 49500 |
| Direct returned paths | 95 | 0 |
| Official singleton passes / 360 | 95 | 90 |
| Singleton hits excluding endpoint collision / 360 | 94 | 89 |
| Distinct normalized intermediate IDs recovered / 219 | 67 | 57 |
| Official all-three passes / 157 | 1 | 2 |
| Official singleton mean NDCG@500 | 0.0793 | 0.1173 |
| Official all-three mean NDCG@500 | 0.0025 | 0.0046 |

Excluding the endpoint-collision combined asset leaves **0/156 ARAGORN versus 1/156 ARAX**. Each denominator includes one no-results check. Restricting further to fully normalized, distinct endpoints and intermediates leaves **0/127 versus 1/127**.

ARAX's distinct combined recovery is **hydroquinone–melanosis**, `length-046-001`, first qualifying path rank **4**. Its expected normalized IDs are `NCBIGene:7299`, `GO:0042438`, and `CHEBI:25179`. ARAGORN failed this asset. This establishes unordered node co-occurrence, not preservation of source order or biological relation correctness. It is one of the nine chains supported by the separately audited full graph; the other eight combined checks also failed in ARAX.

Both services' other official combined pass is `length-014-001`: expected `MESH:D005438` and the drug endpoint both normalize to `CHEBI:50885`. Its singleton hit is excluded from adjusted intermediate recovery. Official counts and ranks remain unmodified. Official ranks include 95 direct ARAGORN entries, versus zero direct ARAX entries.

## Distinct intermediate recovery by DrugMechDB source type

Found means recovered as a non-endpoint expected node in at least one applicable query. Each submitted ID is counted once; hits in unrelated queries do not count. Recovery = Found / Mapped. Types are original DrugMechDB labels. The mixed-type row prevents double counting one inconsistently labeled source ID.

| Node type | Expected | Mapped | ARAGORN found | ARAGORN recovery | ARAX found | ARAX recovery |
|---|---:|---:|---:|---:|---:|---:|
| BiologicalProcess | 67 | 64 | 6 | 9.4% | 6 | 9.4% |
| Cell | 2 | 2 | 0 | 0.0% | 0 | 0.0% |
| CellularComponent | 5 | 5 | 0 | 0.0% | 0 | 0.0% |
| CellularComponent / ChemicalSubstance | 1 | 1 | 0 | 0.0% | 0 | 0.0% |
| ChemicalSubstance | 19 | 18 | 11 | 61.1% | 8 | 44.4% |
| Disease | 2 | 2 | 1 | 50.0% | 2 | 100.0% |
| Drug | 2 | 2 | 0 | 0.0% | 0 | 0.0% |
| GeneFamily | 15 | 1 | 0 | 0.0% | 0 | 0.0% |
| GrossAnatomicalStructure | 2 | 2 | 0 | 0.0% | 0 | 0.0% |
| MacromolecularComplex | 1 | 1 | 0 | 0.0% | 0 | 0.0% |
| MolecularActivity | 3 | 3 | 1 | 33.3% | 0 | 0.0% |
| OrganismTaxon | 26 | 25 | 10 | 40.0% | 8 | 32.0% |
| Pathway | 6 | 6 | 0 | 0.0% | 0 | 0.0% |
| PhenotypicFeature | 23 | 22 | 4 | 18.2% | 4 | 18.2% |
| Protein | 66 | 65 | 34 | 52.3% | 29 | 44.6% |
| TOTAL | 240 | 219 | 67 | 30.6% | 57 | 26.0% |

The recovered sets overlap on 43 distinct IDs; ARAX adds 14 IDs not recovered by ARAGORN, while ARAGORN adds 24 not recovered by ARAX. ARAX recovers fewer distinct intermediates overall but has a higher official singleton NDCG and one distinct combined recovery. These are different metrics, not evidence that one service is uniformly better.

## Limits

Both services normalized 219/240 expected intermediate IDs. The separate full-graph audit found 202 keys present; ARAX responses do not establish their graph build. Full-graph coverage does not prove search-graph membership. No pre-ranking candidate lists were captured. These are one-run results for a selected cohort, not a measure of run-to-run variability.

See [README.md](README.md) for portable offline and live reproduction instructions.
