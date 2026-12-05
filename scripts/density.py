#!/usr/bin/env python3
"""Summarize the matched CBS Bypass experiment by map and agent count."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from analysis import summary


def summarize(directory):
    manifest = json.loads((directory / 'manifest.json').read_text())
    groups = defaultdict(dict)
    for line in (directory / 'runs.jsonl').read_text().splitlines():
        row = json.loads(line)
        if row['fingerprint'] != manifest['fingerprint']:
            raise ValueError('Run fingerprint does not match manifest')
        cell = groups[row['map'], row['k']]
        key = row['scenario'], row['solver']
        if key in cell:
            raise ValueError(f'Duplicate run: {row["run_id"]}')
        cell[key] = row

    for (name, agents), cell in sorted(groups.items()):
        pairs = []
        for sid in manifest['config']['scenario_ids']:
            off = cell.get((sid, 'cbs-earliest'))
            on = cell.get((sid, 'cbs-bypass'))
            if off and on:
                pairs.append((off, on))
        solved = [(a['result'], b['result']) for a, b in pairs
                  if a['status'] == b['status'] == 'solved']
        if any(a['cost'] != b['cost'] for a, b in solved):
            raise ValueError(f'Optimal CBS variants disagree on {name}, k={agents}')
        row = {'map': name, 'agents': agents, 'pairs': len(pairs),
               'both_solved': len(solved),
               'off_only': sum(a['status'] == 'solved' and b['status'] != 'solved' for a, b in pairs),
               'on_only': sum(b['status'] == 'solved' and a['status'] != 'solved' for a, b in pairs)}
        for side, variant in enumerate(('cbs-earliest', 'cbs-bypass')):
            prefix = ('off', 'on')[side]
            statuses = Counter(r['status'] for (_, v), r in cell.items() if v == variant)
            row[prefix + '_status'] = json.dumps(statuses, sort_keys=True)
            for metric in ('runtime', 'hl_expanded', 'peak_memory_kb'):
                values = [pair[side][metric] for pair in solved]
                row[f'{prefix}_median_{metric}'] = median(values) if values else None
        for metric in ('runtime', 'hl_expanded', 'peak_memory_kb'):
            change = summary([b[metric] - a[metric] for a, b in solved])
            row[f'paired_delta_{metric}'] = change['median']
            row[f'paired_iqr_{metric}'] = change['iqr']
        row['bypasses'] = sum(b['result'].get('bypass_accepted', 0) for _, b in pairs)
        ecbs = [r for (_, v), r in cell.items() if v == 'ecbs-1.10']
        row['ecbs_status'] = json.dumps(Counter(r['status'] for r in ecbs), sort_keys=True)
        exact, upper = [], []
        for r in ecbs:
            if r['status'] != 'solved':
                continue
            cost = r['result']['cost']
            refs = [cell.get((r['scenario'], v)) for v in ('cbs-earliest', 'cbs-bypass')]
            optimum = next((ref['result']['cost'] for ref in refs
                            if ref and ref['status'] == 'solved'), None)
            lb = r['result'].get('certified_lb')
            if optimum is not None:
                if not optimum <= cost <= 1.1 * optimum + 1e-9 or (lb is not None and lb > optimum):
                    raise ValueError(f'ECBS bound failed on {r["run_id"]}')
                if optimum:
                    exact.append((cost - optimum) / optimum)
            elif lb and r['result'].get('frontier_consistent') and 0 < lb <= cost:
                upper.append((cost - lb) / lb)
        row.update(exact_gap_count=len(exact), max_exact_gap=max(exact, default=None),
                   upper_gap_count=len(upper), max_upper_gap=max(upper, default=None))
        yield row


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    rows = list(summarize(args.directory))
    if not rows:
        parser.error('no runs to summarize')
    with (args.directory / 'summary.csv').open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
