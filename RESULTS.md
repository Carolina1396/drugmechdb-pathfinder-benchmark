# ARAX versus ARAGORN Pathfinder — DrugMechDB, December 21, 2026

We compared ARAGORN and ARAX Pathfinder on 100 DrugMechDB drug–disease pairs, covering 157 reference paths with three intermediates each.

## Normalization and graph coverage

Many intermediates appear in multiple paths. Counting each submitted intermediate ID once gives 240 distinct expected intermediates.
Successful normalization does **not** mean that a node exists in the graph. The 240 distinct expected intermediate input IDs fall into three groups:

| Group | Count |
|---|---:|
| Did not normalize; original ID also absent from the audited full graph | 21 |
| Normalized, but preferred ID absent from the audited full graph | 17 |
| Normalized, with preferred ID present in the audited full graph | 202 |
| **Total expected intermediate IDs** | **240** |

Thus **240 − 21 = 219 normalized IDs**, and **219 − 17 = 202 IDs with graph coverage**. These counts refer to submitted intermediate IDs, not a count of unique graph nodes after identifier merges.

<details>
<summary><strong>21 intermediate IDs that did not normalize</strong></summary>

Node Normalizer returned no mapping for these IDs, so the harness kept the submitted IDs. All 21 were absent under those IDs in the audited graph. This does not prove that the biological entities are absent under every possible alternative identifier. Names below are from DrugMechDB.

| Submitted ID | DrugMechDB name |
|---|---|
| `GO:0015711` | Organic anion transport |
| `GO:0016575` | histone deacetylation |
| `GO:0046323` | Glucose import |
| `InterPro:IPR000217` | Tubulin |
| `InterPro:IPR001128` | Cytochrome P450 |
| `InterPro:IPR001460` | Penicillin-binding protein, transpeptidase |
| `InterPro:IPR001696` | Voltage gated sodium channel, alpha subunit |
| `InterPro:IPR005446` | voltage dependent l-type calcium channels |
| `InterPro:IPR005884` | Fumarate reductase, flavoprotein subunit |
| `InterPro:IPR006028` | Gamma-aminobutyric acid A receptor/Glycine receptor alpha |
| `InterPro:IPR013759` | DNA topoisomerase, type IIA, subunit B, C-terminal |
| `InterPro:IPR013760` | DNA topoisomerase, type IIA-like domain superfamily |
| `InterPro:IPR016248` | Fibroblast growth factor receptor family |
| `InterPro:IPR035516` | DNA gyrase/topoisomerase IV, subunit A, C-terminal |
| `MESH:D000066829` | Neuroprotection |
| `MESH:D054368` | Laxatives |
| `NCBITaxon:11103` | Hepacivirus C |
| `PFAM:PF00809` | Dihydropteroate synthase |
| `PFAM:PF06512` | Sodium ion transport-associated |
| `PFAM:PF11590` | DNA polymerase catalytic subunit Pol |
| `UniProtKB:S7JCG1` | Elongation factor G |

</details>

<details>
<summary><strong>17 intermediate IDs that normalized but were absent from the graph</strong></summary>

None matched another node through the saved Node Normalizer equivalents or the graph's stored aliases. Twelve retained UniProt IDs, three retained taxonomy IDs, and two changed from UniProt to NCBI Gene IDs.

| Submitted ID | Preferred ID checked in graph | DrugMechDB name |
|---|---|---|
| `NCBITaxon:100942` | `NCBITaxon:100942` | Chrysops sp. |
| `NCBITaxon:237561` | `NCBITaxon:237561` | Candida albicans SC5314 |
| `NCBITaxon:51028` | `NCBITaxon:51028` | Enterobius vermicularis |
| `UniProtKB:B3CTE7` | `UniProtKB:B3CTE7` | Elongation factor G |
| `UniProtKB:B5RLS3` | `UniProtKB:B5RLS3` | 30S ribosomal protein S9 |
| `UniProtKB:B5RMG4` | `UniProtKB:B5RMG4` | 30S ribosomal protein S4 |
| `UniProtKB:P0AES5` | `UniProtKB:P0AES5` | DNA gyrase subunit A |
| `UniProtKB:P0AFI4` | `UniProtKB:P0AFI4` | DNA topoisomerase 4 subunit A |
| `UniProtKB:P0DG02` | `NCBIGene:69900861` | DNA gyrase subunit A |
| `UniProtKB:P0DG06` | `UniProtKB:P0DG06` | DNA topoisomerase 4 subunit A |
| `UniProtKB:P22446` | `UniProtKB:P22446` | DNA gyrase subunit A (Mycoplasma pneumoniae) |
| `UniProtKB:P46775` | `NCBIGene:66608889` | 30S ribosomal protein S4 |
| `UniProtKB:P75179` | `UniProtKB:P75179` | 30S ribosomal protein S9 |
| `UniProtKB:P75352` | `UniProtKB:P75352` | DNA topoisomerase 4 subunit A (Mycoplasma pneumoniae) |
| `UniProtKB:P87764` | `UniProtKB:P87764` | Nonstructural protein 5b |
| `UniProtKB:Q8DR59` | `UniProtKB:Q8DR59` | Penicillin-binding protein 1A |
| `UniProtKB:Q8ZB62` | `UniProtKB:Q8ZB62` | 30S ribosomal protein S9 |

</details>

[Per-ID audit evidence](results/coverage/node-coverage.csv) · [Graph identity and audit totals](results/coverage/summary.json)


### Results

Of the **202 expected intermediate IDs present in the audited full graph**, ARAGORN recovered **67 (33.2%)** and ARAX recovered **57 (28.2%)**. An intermediate counts as recovered if found in at least one query where it was expected. Each ID counts once, and the known endpoint-collision hit is excluded.

Results: [ARAGORN](results/aragorn/) · [ARAX](results/arax/). Service endpoints: `https://shepherd.ci.transltr.io/aragorn/query` and `https://shepherd.ci.transltr.io/arax/query`.

## Distinct intermediate recovery by DrugMechDB source type

**Expected** counts distinct intermediate input IDs. **Mapped** counts those successfully normalized. **In audited graph** counts those whose preferred ID exists in the audited full graph. **Found** counts those recovered at least once in an applicable query. **Recovery = Found ÷ In audited graph**. Types are the original DrugMechDB labels.

This table uses graph coverage as the denominator (202 overall). The saved original recovery summaries use normalization as the denominator (219 overall); the recovered counts are unchanged. This is a comparison against the same audited reference graph, not proof that both deployed workers used that exact graph or search graph.

One ID, `MESH:D012338`, is labeled both CellularComponent and ChemicalSubstance in the source. It is counted once in the mixed-type row so the totals include all 240 IDs.

| Node type | Expected | Mapped | In audited graph | ARAGORN found | ARAGORN recovery | ARAX found | ARAX recovery |
|---|---:|---:|---:|---:|---:|---:|---:|
| ChemicalSubstance | 19 | 18 | 18 | 11 | 61.1% | 8 | 44.4% |
| Protein | 66 | 65 | 51 | 34 | 66.7% | 29 | 56.9% |
| Disease | 2 | 2 | 2 | 1 | 50.0% | 2 | 100.0% |
| OrganismTaxon | 26 | 25 | 22 | 10 | 45.5% | 8 | 36.4% |
| MolecularActivity | 3 | 3 | 3 | 1 | 33.3% | 0 | 0.0% |
| PhenotypicFeature | 23 | 22 | 22 | 4 | 18.2% | 4 | 18.2% |
| BiologicalProcess | 67 | 64 | 64 | 6 | 9.4% | 6 | 9.4% |
| Cell | 2 | 2 | 2 | 0 | 0.0% | 0 | 0.0% |
| CellularComponent | 5 | 5 | 5 | 0 | 0.0% | 0 | 0.0% |
| Drug | 2 | 2 | 2 | 0 | 0.0% | 0 | 0.0% |
| GeneFamily | 15 | 1 | 1 | 0 | 0.0% | 0 | 0.0% |
| GrossAnatomicalStructure | 2 | 2 | 2 | 0 | 0.0% | 0 | 0.0% |
| MacromolecularComplex | 1 | 1 | 1 | 0 | 0.0% | 0 | 0.0% |
| Pathway | 6 | 6 | 6 | 0 | 0.0% | 0 | 0.0% |
| CellularComponent / ChemicalSubstance | 1 | 1 | 1 | 0 | 0.0% | 0 | 0.0% |
| TOTAL | 240 | 219 | 202 | 67 | 33.2% | 57 | 28.2% |

## Limits

ARAGORN responses record the graph release but not its build hash; ARAX responses do not establish their graph build. The full-graph audit therefore does not prove the exact graph or search-graph coverage at each service’s execution time. No pre-ranking candidate lists were captured, so these results cannot distinguish retrieval misses from ranking misses. These are one-run results for a selected cohort, not a measure of run-to-run variability.

See [README.md](README.md) for portable offline and live reproduction instructions.
