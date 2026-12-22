#!/usr/bin/env python3
"""Verify the frozen selection and replay both services' metrics offline.

Python 3.11+, standard library only. No network or Shepherd installation.
"""
import argparse
import ast
import csv
import gzip
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def csv_rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def save_csv(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def metrics():
    # Compile only unmodified pure functions from the bundled pinned upstream
    # source; avoid importing its HTTP clients and application initialization.
    scope = dict(Any=Any, Dict=Dict, List=List, Optional=Optional, Set=Set,
                 log2=math.log2, NDCG_CUTOFF=500)
    names = {'binding_ids', 'merge_expected_nodes', 'ranked_paths',
             'path_curies', 'visited_expected_nodes', 'pathfinder_ndcg'}
    for name in ['trapi.py', 'pathfinder_test_runner.py']:
        path = ROOT / 'vendor/testharness' / name
        nodes = [n for n in ast.parse(path.read_text()).body
                 if isinstance(n, ast.FunctionDef) and n.name in names]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), scope)
    return scope


def unpack(archive, destination):
    with tarfile.open(archive, 'r:xz') as stream:
        for member in stream:
            relative = Path(member.name)
            if relative.is_absolute() or '..' in relative.parts or not (member.isfile() or member.isdir()):
                raise ValueError(f'Unsupported archive member: {member.name}')
            target = destination / relative
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with stream.extractfile(member) as source, target.open('wb') as out:
                    shutil.copyfileobj(source, out)


def replay(target, work, source, helper):
    baseline = ROOT / 'results' / target
    evidence = work / target
    unpack(ROOT / 'evidence' / f'{target}.tar.xz', work)
    suite, provenance = read(baseline/'suite.json'), read(baseline/'asset-provenance.json')
    official = {r['asset_id']:r for r in csv_rows(baseline/'asset_summary.csv')}
    raw_official = {}
    for report in (evidence/'official-reports').glob('*.json'):
        for row in read(report)['results']:
            raw_official[row['asset_id']] = next(a for a in row['agents'] if a['agent']=='shepherd-'+target)
    assert set(raw_official) == set(official), 'Incomplete upstream reports'
    types = defaultdict(set)
    for asset in provenance['assets'].values():
        for ref in asset['references']:
            nodes = {n['id']:n for n in source[ref['reference_id']]['nodes']}
            for node in ref['source_node_sequence'][1:-1]:
                types[provenance['namespace_spellings'][node]].add(nodes[node]['label'])
    results, queries, checks, preferred = [], [], [], {}
    for cid, case in suite['test_cases'].items():
        mapping = read(evidence/'cases'/f'{cid}.json')
        normalization = read(evidence/'normalization'/f'{cid}.json')
        assert normalization['status_code']==200
        norm = normalization['response']
        for curie, node in norm.items():
            value = node['id']['identifier'] if node else curie
            assert mapping['normalized_curies'].get(curie,curie)==value
            if curie in preferred:
                assert preferred[curie]==(value,bool(node))
            preferred[curie]=(value,bool(node))
        raw = evidence/'raw'/mapping['query_hashes'][0]
        response = read(raw/'responses.json')['shepherd-'+target]
        assert response['status_code']==200
        message = response['response']['message']
        paths = helper['ranked_paths'](message)
        path_nodes = [helper['path_curies'](message,p) for p in paths]
        queries.append(dict(case_id=cid, returned_paths=len(paths)))
        first=case['test_assets'][0]
        endpoints={preferred[first['source_input_id']][0],preferred[first['target_input_id']][0]}
        for asset in case['test_assets']:
            aid=asset['id']
            expected=helper['merge_expected_nodes']([[preferred[i][0] for i in n['ids']] for n in asset['path_nodes']])
            rank=next((i for i,nodes in enumerate(path_nodes,1)
                       if len(helper['visited_expected_nodes'](expected,nodes)) >= max(1,asset['minimum_required_path_nodes'])),None)
            status='PASSED' if rank is not None else 'FAILED' if paths else 'NO_RESULTS'
            ndcg=helper['pathfinder_ndcg'](message,[list(n) for n in expected],asset['minimum_required_path_nodes'])
            saved=official[aid]
            assert status==saved['status']==raw_official[aid]['status'],aid
            assert (rank or '')==(int(saved['first_matching_rank']) if saved['first_matching_rank'] else ''),aid
            assert math.isclose(ndcg,float(saved['ndcg_at_500']),abs_tol=1e-12),aid
            assert math.isclose(ndcg,float(raw_official[aid]['ndcg']),abs_tol=1e-12),aid
            collision=any(group & endpoints for group in expected)
            results.append(dict(case_id=cid,asset_id=aid,status=status,first_matching_rank=rank,ndcg_at_500=ndcg,
                                kind=provenance['assets'][aid]['kind'],endpoint_collision=collision))
            if provenance['assets'][aid]['kind']=='singleton':
                curie=asset['path_nodes'][0]['ids'][0]
                checks.append(dict(case_id=cid,source_id=curie,mapped=preferred[curie][1],
                                   found=status=='PASSED' and not collision,official_found=status=='PASSED'))
        print(f'{target}: {len(queries)}/100 responses verified',flush=True) if len(queries)%25==0 else None
    assert len(checks)==360 and len(results)==517
    distinct=[]
    for curie in sorted(types):
        group=[r for r in checks if r['source_id']==curie]
        distinct.append(dict(source_id=curie,node_type=' / '.join(sorted(types[curie])),mapped=preferred[curie][1],
                             found=any(r['found'] for r in group),official_found=any(r['official_found'] for r in group)))
    expected_types={r['node_type']:r for r in csv_rows(baseline/'recovery-by-node-type/summary.csv')}
    type_rows=[]
    for typ in [*sorted({r['node_type'] for r in distinct}),'TOTAL']:
        group=distinct if typ=='TOTAL' else [r for r in distinct if r['node_type']==typ]
        mapped=sum(r['mapped'] for r in group); found=sum(r['found'] and r['mapped'] for r in group)
        row=dict(node_type=typ,distinct_expected=len(group),mapped=mapped,found=found,
                 recovery_percent=round(100*found/mapped,2) if mapped else None)
        for key in ['distinct_expected','mapped','found']:
            assert row[key]==int(expected_types[typ][key]),(typ,key)
        type_rows.append(row)
    save_csv(evidence/'recomputed-assets.csv',results)
    save_csv(evidence/'recomputed-node-types.csv',type_rows)
    summary=dict(queries=len(queries),returned_paths=sum(r['returned_paths'] for r in queries),
                 official_statuses=dict(Counter(r['status'] for r in results)),
                 singleton_hits_excluding_endpoint_collision=sum(r['found'] for r in checks),
                 distinct_normalized_found=sum(r['found'] and r['mapped'] for r in distinct),
                 distinct_normalized_expected=sum(r['mapped'] for r in distinct),
                 combined_hits_excluding_endpoint_collision=sum(r['kind']=='all_intermediates' and r['status']=='PASSED' and not r['endpoint_collision'] for r in results))
    assert summary['returned_paths']==read(baseline/'summary.json')['returned_paths']
    (evidence/'recomputed-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary


def main():
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'work/replay')
    args=parser.parse_args()
    for line in (ROOT/'CHECKSUMS.sha256').read_text().splitlines():
        expected,name=line.split('  ',1)
        assert digest(ROOT/name)==expected,f'Checksum mismatch: {name}'
    args.output.mkdir(parents=True,exist_ok=False)
    source_bytes=gzip.decompress((ROOT/'inputs/source/indication_paths.json.gz').read_bytes())
    assert hashlib.sha256(source_bytes).hexdigest()==read(ROOT/'inputs/source/provenance.json')['sha256']
    source={r['graph']['_id']:r for r in json.loads(source_bytes)}
    with tempfile.TemporaryDirectory() as temporary:
        cohort=Path(temporary)/'cohort'
        subprocess.run([sys.executable,str(ROOT/'code/prepare_length_cohort.py'),'--output',str(cohort)],check=True,stdout=subprocess.DEVNULL)
        for path in (ROOT/'inputs/cohort').rglob('*.json'):
            assert read(path)==read(cohort/path.relative_to(ROOT/'inputs/cohort')),path
    print('Checksums and deterministic cohort selection verified.',flush=True)
    helper=metrics()
    summary={target:replay(target,args.output,source,helper) for target in ['aragorn','arax']}
    for cid in read(ROOT/'results/aragorn/suite.json')['test_cases']:
        def query(target):
            base=args.output/target
            mapping=read(base/'cases'/f'{cid}.json')
            return read(base/'raw'/mapping['query_hashes'][0]/'request.json'),mapping['normalized_curies']
        assert query('aragorn')==query('arax'),cid
    (args.output/'comparison.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
    print('PASS: 1,034 asset outcomes, ranks, NDCG, source-type recovery and matched query inputs verified offline.')


if __name__=='__main__':
    main()
