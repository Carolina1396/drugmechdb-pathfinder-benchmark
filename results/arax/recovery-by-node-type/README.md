# DrugMechDB intermediate recovery by source node type

Scope: the frozen 100-pair, exactly-three-intermediate cohort in this report’s parent run directory. Its provenance.json identifies the service target. This summary issues no new service queries and does not change official results.

- **Distinct expected:** distinct submitted intermediate IDs across the cohort, before preferred-ID merges. Each is counted once in its original DrugMechDB type, not its normalized Biolink category.
- **Mapped:** Node Normalizer returned a preferred identifier, including unchanged identifiers.
- **In full graph:** effective identifier exists as a key in the separately audited full tier-0 graph. This is coverage in the separately audited reference graph, not proof of membership in the evaluated service’s search graph or deployed graph build.
- **Found:** a mapped expected ID passes its singleton check in at least one query where that ID was expected, excluding checks where it normalized to a query endpoint. A node's appearance in an unrelated query does not count. Multiple successful queries count once.
- **Recovery:** Found / Mapped. N/A means there were no mapped IDs of that type.

| DrugMechDB node type | Distinct expected | Mapped | In full graph | Found | Recovery |
|---|---:|---:|---:|---:|---:|
| BiologicalProcess | 67 | 64 | 64 | 6 | 9.4% |
| Cell | 2 | 2 | 2 | 0 | 0.0% |
| CellularComponent | 5 | 5 | 5 | 0 | 0.0% |
| CellularComponent / ChemicalSubstance | 1 | 1 | 1 | 0 | 0.0% |
| ChemicalSubstance | 19 | 18 | 18 | 8 | 44.4% |
| Disease | 2 | 2 | 2 | 2 | 100.0% |
| Drug | 2 | 2 | 2 | 0 | 0.0% |
| GeneFamily | 15 | 1 | 1 | 0 | 0.0% |
| GrossAnatomicalStructure | 2 | 2 | 2 | 0 | 0.0% |
| MacromolecularComplex | 1 | 1 | 1 | 0 | 0.0% |
| MolecularActivity | 3 | 3 | 3 | 0 | 0.0% |
| OrganismTaxon | 26 | 25 | 22 | 8 | 32.0% |
| Pathway | 6 | 6 | 6 | 0 | 0.0% |
| PhenotypicFeature | 23 | 22 | 22 | 4 | 18.2% |
| Protein | 66 | 65 | 51 | 29 | 44.6% |
| TOTAL | 240 | 219 | 202 | 57 | 26.0% |

One ID, `MESH:D012338`, has conflicting source labels (CellularComponent and ChemicalSubstance). It is counted once in a separate mixed-type row.

The official harness counts endpoint presence. The main table excludes the known endpoint-collision hit (`length-014-003`, `MESH:D005438` → `CHEBI:50885`) because it is not recovery of an intermediate. The `official_found` columns preserve the unadjusted counts; no official files are overwritten.

This is distinct-node recovery, not the probability of recovery for every query. A node expected in several queries can count as found even if recovered in only one. `case-node-summary.csv` instead counts each distinct (query, expected ID) check; `case-node-checks.csv` supplies its evidence. `distinct-nodes.csv` lists every ID, source type, mapping, graph coverage and successful-case count. The table measures individual intermediate recovery, not recovery of all three together, ordering, or biological relation correctness.

Input and script hashes are saved in `provenance.json`. Reproduce with `official-suite/recovery_by_node_type.py --run <run-directory> --source <frozen indication_paths.json> --coverage <coverage/verified-build/node-coverage.json>`.
