#!/usr/bin/env python3
"""Controlled TV4 smoke ablation: CBS policies/Bypass vs independent oracle, with saved paths."""
import argparse
import csv
import hashlib
import json
import math
import platform
import random
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis import analyze


def run(cli, cbs, output, cases=24, seed=20261129):
    if cases < 1:
        raise ValueError('cases must be positive')
    cli, cbs, output = Path(cli).resolve(), Path(cbs).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    cases_dir = output/'cases'; cases_dir.mkdir(exist_ok=True)
    rng = random.Random(seed)
    rows, raw, references, failures = [], [], {}, []
    def invoke(exe, args):
        p = subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True, timeout=15)
        result = json.loads(p.stdout or p.stderr)
        if p.returncode != 0:
            raise ValueError(f'{exe.name} failed: {result}')
        return result
    for i in range(cases):
        name = f'tv4-dev-{i:03d}'
        k = 2 if i < cases//2 else 3
        cells = list(range(12))
        starts, goals = rng.sample(cells, k), rng.sample(cells, k)
        (cases_dir/(name+'.map')).write_text('type octile\nheight 3\nwidth 4\nmap\n....\n....\n....\n')
        (cases_dir/(name+'.inst')).write_text('mapf-instance 1\nmap '+name+'.map\nagents '+str(k)+'\n'+
            '\n'.join(f'{s%4} {s//4} {g%4} {g//4}' for s, g in zip(starts, goals))+'\n')
        (cases_dir/(name+'.mapf')).write_text('3 4\n....\n....\n....\n'+str(k)+'\n'+
            '\n'.join(f'{s//4} {s%4} {g//4} {g%4}' for s, g in zip(starts, goals))+'\n')
        reference = invoke(cli, ['--mode', 'oracle', '--instance', cases_dir/(name+'.mapf'), '--timeout', 10])
        references[name] = reference
        if reference['status'] != 'solved':
            failures.append({'instance': name, 'issue': 'oracle did not solve', 'status': reference['status']})
            continue
        variants = [(p, b) for p in ('first', 'earliest', 'cardinal') for b in ('off', 'on')]
        # Rotate order between instances; all runs are sequential.
        variants = variants[i % len(variants):]+variants[:i % len(variants)]
        for policy, bypass in variants:
            result = invoke(cbs, ['--instance', cases_dir/(name+'.inst'), '--solver', 'cbs',
                                 '--conflict', policy, '--bypass', bypass, '--timeout', 10])
            ok = (result.get('status') == 'success' and result.get('validity') is True and
                  result.get('validation_source') == 'independent_tv4' and result['cost'] == reference['cost'])
            if not ok:
                failures.append({'instance': name, 'policy': policy, 'bypass': bypass, 'result': result})
            runtime = result.get('runtime', 0)
            if not math.isfinite(runtime) or runtime < 0:
                raise ValueError('invalid runtime')
            record = {'instance_id': name, 'solver': f'cbs-{policy}-bypass-{bypass}',
                      'status': 'solved' if ok else 'invalid', 'validity': 'true' if ok else 'false',
                      'runtime': runtime, 'cost': result.get('cost') if ok else '',
                      'expanded': result['expanded'], 'generated': result['generated'],
                      'll_calls': result['ll_calls'], 'bypass_attempts': result['bypass_attempts'],
                      'bypass_accepted': result['bypass_accepted'], 'bypass_s': result['bypass_s']}
            rows.append(record)
            raw.append({'instance_id': name, 'solver': record['solver'], 'result': result})
    csv_path = output/'runs.csv'
    if rows:
        with csv_path.open('w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    (output/'runs.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in raw))
    (output/'oracle_references.json').write_text(json.dumps(references, indent=2)+'\n')
    comparisons = {}
    if rows:
        for policy in ('first', 'earliest', 'cardinal'):
            a, b = f'cbs-{policy}-bypass-off', f'cbs-{policy}-bypass-on'
            comparisons[policy] = analyze(csv_path, a, b, timeout=10., seed=seed)
    binary_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (cli, cbs)}
    report = {'cases': cases, 'seed': seed, 'runs': len(rows),
              'independently_validated_optimal_runs': sum(r['status'] == 'solved' for r in rows),
              'bypass_acceptances': sum(r['bypass_accepted'] for r in rows), 'failures': failures,
              'platform': platform.platform(), 'workers': 1, 'mode': 'controlled', 'build_type': 'Release',
              'binary_sha256': binary_hashes, 'comparisons': comparisons,
              'limitations': ['Generated development cases on an open 3x4 grid; not the official MovingAI held-out benchmark.',
                  'Tiny runtimes measure smoke-test behavior, not general scalability or a promised speedup.',
                  'Each generated instance is independent; do not treat all six variants of one instance as independent samples.']}
    (output/'summary.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', default='build-team/tv4_cli')
    parser.add_argument('--cbs', default='build-team/tv4_cbs')
    parser.add_argument('--output-dir', default='build-team/verification')
    parser.add_argument('--cases', type=int, default=24)
    parser.add_argument('--seed', type=int, default=20261129)
    args = parser.parse_args()
    try:
        result = run(args.cli, args.cbs, args.output_dir, args.cases, args.seed)
        print(json.dumps({k: result[k] for k in ('cases', 'runs', 'independently_validated_optimal_runs', 'bypass_acceptances', 'failures')}, indent=2))
        raise SystemExit(1 if result['failures'] else 0)
    except (ValueError, OSError, KeyError, subprocess.TimeoutExpired) as error:
        parser.exit(2, str(error)+'\n')
