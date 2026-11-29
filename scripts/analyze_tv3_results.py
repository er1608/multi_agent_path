#!/usr/bin/env python3
"""Audit TV3 JSONL metadata and compute stratified statistics of self-reported results."""
import argparse
import csv
import hashlib
import itertools
import json
import math
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_results import analyze


def analyze_legacy(source, output):
    source, output = Path(source), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    latest, malformed = {}, []
    for line_number, line in enumerate(source.read_text(encoding='utf-8-sig').splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            latest[row['run_id']] = row
        except (ValueError, KeyError, TypeError) as error:
            malformed.append({'line': line_number, 'error': str(error)})
    groups, flat, cost_sets, metadata = defaultdict(list), [], defaultdict(dict), []
    issues = []
    for row in latest.values():
        result = row.get('result') or {}
        solver = row['solver_name']
        seed = row.get('seed', 0)
        iid = f"{row['instance_id']}|seed={seed}"
        status = {'success': 'solved', 'memout': 'resource_limit', 'no_solution': 'infeasible'}.get(result.get('status', row.get('status')), result.get('status', row.get('status', 'error')))
        if row.get('runner_status') != 'ok' or row.get('returncode') not in {0, None}:
            status = 'timeout' if row.get('runner_status') == 'killed' else 'error'
        if status not in {'solved', 'timeout', 'resource_limit', 'infeasible', 'invalid', 'error'}:
            status = 'error'
        claimed_valid = result.get('validity', result.get('valid')) is True
        cost = result.get('cost', result.get('soc'))
        runtime = result.get('runtime', result.get('runtime_s', row.get('wall_time_s', 0)))
        timeout = row.get('timeout_s', 60)
        if type(runtime) not in (int, float) or not math.isfinite(runtime) or runtime < 0:
            issues.append({'run_id': row['run_id'], 'issue': 'invalid runtime'})
            status, runtime = 'error', 0
        if status == 'solved' and (not claimed_valid or type(cost) is not int or cost < 0):
            status = 'invalid'
        if status == 'solved' and runtime >= timeout:
            status = 'timeout'
        lb = result.get('independent_lb', result.get('lb_independent'))
        if status == 'solved' and isinstance(lb, (int, float)) and lb > cost:
            issues.append({'run_id': row['run_id'], 'issue': 'independent LB exceeds cost'})
            status = 'invalid'
        flatrow = {'instance_id': iid, 'solver': solver, 'status': status,
                   'validity': 'true' if status == 'solved' else '', 'runtime': runtime,
                   'cost': cost if status == 'solved' else '',
                   'validation_source': 'solver_self_reported_no_paths',
                   'map': row['map'], 'k': row['k'], 'seed': seed,
                   'mode': row.get('mode'), 'workers': row.get('workers'), 'timeout': timeout}
        flat.append(flatrow)
        groups[(row['map'], row['k'], timeout)].append(flatrow)
        if status == 'solved':
            cost_sets[iid][solver] = cost
        metadata.append((row.get('mode'), row.get('workers')))
    disagreements = [{'instance_id': iid, 'solver_costs': costs} for iid, costs in cost_sets.items()
                     if len(set(costs.values())) > 1]
    csv_path = output/'self_reported_rows.csv'
    if flat:
        with csv_path.open('w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=list(flat[0]))
            writer.writeheader(); writer.writerows(flat)
    comparisons = []
    for (map_name, k, timeout), rows in sorted(groups.items()):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'rows.csv'
            with p.open('w', newline='') as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                writer.writeheader(); writer.writerows(rows)
            for a, b in itertools.combinations(sorted({r['solver'] for r in rows}), 2):
                try:
                    report = analyze(p, a, b, timeout)
                    report['evidence_level'] = 'solver_self_reported_no_paths'
                    comparisons.append({'map': map_name, 'k': k, 'a': a, 'b': b, 'statistics': report})
                except ValueError as error:
                    issues.append({'map': map_name, 'k': k, 'a': a, 'b': b, 'issue': str(error)})
    counts = {}
    for name in sorted({r['solver'] for r in flat}):
        rows = [r for r in flat if r['solver'] == name]
        counts[name] = {'runs': len(rows), 'claimed_successes': sum(r['status'] == 'solved' for r in rows),
                        'statuses': dict(Counter(r['status'] for r in rows))}
    report = {'source': str(source.resolve()), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'runs_latest': len(latest), 'independently_validated_runs': 0, 'solver_counts': counts,
              'execution_modes': [{'mode': m, 'workers': w, 'count': n} for (m, w), n in Counter(metadata).items()],
              'cost_disagreements_among_claimed_optimal_solvers': disagreements,
              'malformed_lines': malformed, 'issues': issues, 'comparisons_by_map_k': comparisons,
              'limitations': ['Legacy JSONL has no paths; all validity evidence is solver self-report, not independent TV4 validation.',
                  'Runs with multiple workers support throughput comparisons; they do not establish controlled single-worker runtime.',
                  'Statistics are split by map/k to avoid pooling nested agent levels; repeated seeds/scenarios may still be dependent.',
                  'Holm inside each comparison adjusts two tests only; this report does not control multiplicity across every stratum/pair.',
                  'No historical frontier certificate is independently validated or promoted by this script.']}
    (output/'summary.json').write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', required=True)
    parser.add_argument('--output-dir', required=True)
    args = parser.parse_args()
    try:
        result = analyze_legacy(args.results, args.output_dir)
        print(json.dumps({k: result[k] for k in ('runs_latest', 'independently_validated_runs', 'solver_counts', 'execution_modes')}, indent=2))
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(2, str(error)+'\n')
