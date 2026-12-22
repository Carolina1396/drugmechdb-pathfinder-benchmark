"""Summarize frozen singleton outcomes by original DrugMechDB node type."""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def save_csv(path, data):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--coverage', type=Path, required=True)
    args = parser.parse_args()
    run = args.run
    provenance = read(run / 'asset-provenance.json')
    assert hashlib.sha256(args.source.read_bytes()).hexdigest() == provenance['inputs']['source']['sha256']
    source = {r['graph']['_id']: r for r in read(args.source)}
    suite = read(run / 'suite.json')
    coverage = {r['source_id']: r for r in read(args.coverage)}
    for norm_path in (run / 'normalization').glob('*.json'):
        for curie, node in read(norm_path)['response'].items():
            if curie in coverage:
                preferred = node['id']['identifier'] if node else curie
                assert coverage[curie]['effective_id'] == preferred, f'Graph audit mapping differs for {curie}'
                assert coverage[curie]['normalized'] == bool(node)
    results = {r['asset_id']: r for r in rows(run / 'asset_summary.csv')}
    audit = {r['asset_id']: r for r in rows(run / 'asset_normalization_statistics.csv')}
    labels, names = defaultdict(set), defaultdict(set)
    for info in provenance['assets'].values():
        for ref in info['references']:
            nodes = {n['id']: n for n in source[ref['reference_id']]['nodes']}
            for original in ref['source_node_sequence'][1:-1]:
                curie = provenance['namespace_spellings'][original]
                labels[curie].add(nodes[original]['label'])
                names[curie].add(nodes[original]['name'])
    source_types = {curie: ' / '.join(sorted(types)) for curie, types in labels.items()}
    checks = []
    for cid, case in suite['test_cases'].items():
        for asset in case['test_assets']:
            aid = asset['id']
            if provenance['assets'][aid]['kind'] != 'singleton':
                continue
            assert len(asset['path_nodes']) == len(asset['path_nodes'][0]['ids']) == 1
            curie = asset['path_nodes'][0]['ids'][0]
            collision = audit[aid]['expected_node_matching_endpoint'] == 'True'
            passed = results[aid]['status'] == 'PASSED'
            checks.append(dict(case_id=cid, asset_id=aid, source_id=curie,
                node_type=source_types[curie], effective_id=coverage[curie]['effective_id'],
                mapped=coverage[curie]['normalized'], in_graph=coverage[curie]['direct_graph_key_present'],
                official_status=results[aid]['status'], endpoint_collision=collision,
                official_found=passed, found=passed and not collision))
    assert len({(r['case_id'], r['source_id']) for r in checks}) == len(checks)
    details = []
    for curie in sorted(labels):
        c = [r for r in checks if r['source_id'] == curie]
        assert c
        details.append(dict(source_id=curie, node_type=source_types[curie],
            names='; '.join(sorted(names[curie])), effective_id=coverage[curie]['effective_id'],
            mapped=coverage[curie]['normalized'], in_graph=coverage[curie]['direct_graph_key_present'],
            expected_cases=len(c), found_cases=sum(r['found'] for r in c),
            found=any(r['found'] for r in c), official_found=any(r['official_found'] for r in c),
            endpoint_collision_cases=sum(r['endpoint_collision'] for r in c),
            asset_ids='; '.join(r['asset_id'] for r in c)))
    def aggregate(data, kind):
        out = []
        for typ in [*sorted({r['node_type'] for r in data}), 'TOTAL']:
            group = data if typ == 'TOTAL' else [r for r in data if r['node_type'] == typ]
            mapped = sum(r['mapped'] for r in group)
            found = sum(r['found'] and r['mapped'] for r in group)
            out.append(dict(node_type=typ, **{kind:len(group)}, mapped=mapped,
                in_graph=sum(r['in_graph'] for r in group), found=found,
                recovery_percent=round(100*found/mapped, 2) if mapped else None,
                official_found=sum(r['official_found'] for r in group),
                found_unmapped=sum(r['found'] and not r['mapped'] for r in group)))
        return out
    summary = aggregate(details, 'distinct_expected')
    per_case = aggregate(checks, 'expected_case_node_checks')
    output = run / 'recovery-by-node-type'
    output.mkdir(exist_ok=True)
    for name, data in [('distinct-nodes', details), ('case-node-checks', checks),
                       ('summary', summary), ('case-node-summary', per_case)]:
        save_csv(output / f'{name}.csv', data)
    inputs = [args.source, args.coverage, run/'asset-provenance.json', run/'suite.json',
              run/'asset_summary.csv', run/'asset_normalization_statistics.csv', Path(__file__)]
    (output/'provenance.json').write_text(json.dumps({str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}, indent=2)+'\n')
    table = ['| DrugMechDB node type | Distinct expected | Mapped | In full graph | Found | Recovery |',
             '|---|---:|---:|---:|---:|---:|']
    for r in summary:
        pct = f"{r['recovery_percent']:.1f}%" if r['recovery_percent'] is not None else 'N/A'
        table.append(f"| {r['node_type']} | {r['distinct_expected']} | {r['mapped']} | {r['in_graph']} | {r['found']} | {pct} |")
    text = '\n'.join(table)
    (output/'README.md').write_text('''# DrugMechDB intermediate recovery by source node type

Scope: the frozen 100-pair, exactly-three-intermediate cohort in this report’s parent run directory. Its provenance.json identifies the service target. This summary issues no new service queries and does not change official results.

- **Distinct expected:** distinct submitted intermediate IDs across the cohort, before preferred-ID merges. Each is counted once in its original DrugMechDB type, not its normalized Biolink category.
- **Mapped:** Node Normalizer returned a preferred identifier, including unchanged identifiers.
- **In full graph:** effective identifier exists as a key in the separately audited full tier-0 graph. This is coverage in the separately audited reference graph, not proof of membership in the evaluated service’s search graph or deployed graph build.
- **Found:** a mapped expected ID passes its singleton check in at least one query where that ID was expected, excluding checks where it normalized to a query endpoint. A node's appearance in an unrelated query does not count. Multiple successful queries count once.
- **Recovery:** Found / Mapped. N/A means there were no mapped IDs of that type.

''' + text + '''

One ID, `MESH:D012338`, has conflicting source labels (CellularComponent and ChemicalSubstance). It is counted once in a separate mixed-type row.

The official harness counts endpoint presence. The main table excludes the known endpoint-collision hit (`length-014-003`, `MESH:D005438` → `CHEBI:50885`) because it is not recovery of an intermediate. The `official_found` columns preserve the unadjusted counts; no official files are overwritten.

This is distinct-node recovery, not the probability of recovery for every query. A node expected in several queries can count as found even if recovered in only one. `case-node-summary.csv` instead counts each distinct (query, expected ID) check; `case-node-checks.csv` supplies its evidence. `distinct-nodes.csv` lists every ID, source type, mapping, graph coverage and successful-case count. The table measures individual intermediate recovery, not recovery of all three together, ordering, or biological relation correctness.

Input and script hashes are saved in `provenance.json`. Reproduce with `official-suite/recovery_by_node_type.py --run <run-directory> --source <frozen indication_paths.json> --coverage <coverage/verified-build/node-coverage.json>`.
''')
    print(text)
    print('Case-node totals:', per_case[-1])
    print('Distinct-node totals:', summary[-1])


if __name__ == '__main__':
    main()
