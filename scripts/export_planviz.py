#!/usr/bin/env python3
"""Validate a MAPF solution and export a map and classic MAPF plan for PlanViz."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_solution import audit
from team_formats import internal_instance, normalized_solution

# Matches PlanViz's classic MAPF state_transition_mapf (not Cartesian U/D).
# Reference: MAPF-Competition/PlanViz, commit d89952442e1aba284804e2fc4f02705194b886c2.
ACTIONS = {(1, 0): 'U', (-1, 0): 'D', (0, 1): 'R', (0, -1): 'L', (0, 0): 'W'}


def export_planviz(cli, instance, solution, output_dir, paths_path=None, paths_format=None):
    checked = audit(Path(cli).resolve(), instance, solution,
                    paths_path=paths_path, paths_format=paths_format)
    validation = checked['validation']
    if not validation['validity'] or not checked['reported_cost_matches']:
        raise ValueError('invalid solution or reported cost mismatch; export refused')
    fields = internal_instance(instance).split()
    height, width = int(fields[0]), int(fields[1])
    grid = fields[2:2+height]
    k, offset = int(fields[2+height]), 3+height
    goals = [[int(fields[offset+4*i+2]), int(fields[offset+4*i+3])] for i in range(k)]
    paths = normalized_solution(solution, paths_path, paths_format, width)['paths']
    costs = []
    for path, goal in zip(paths, goals):
        while len(path)>1 and path[-2]==goal:
            path.pop()
        costs.append(len(path)-1)
    # The classic loader cannot parse empty action strings. A stationary solution
    # gets one display-only wait; its true makespan and SOC remain in metadata.
    display_horizon = max(1, validation['makespan'])
    action_paths = []
    for path in paths:
        actions = [ACTIONS[(b[0]-a[0], b[1]-a[1])] for a, b in zip(path, path[1:])]
        actions.extend(['W']*(display_horizon-len(actions)))
        action_paths.append(','.join(actions))
    plan = {
        'version': '2023 LoRR', 'actionModel': 'MAPF', 'AllValid': 'Yes',
        'teamSize': k, 'start': [[*p[0], 'N/A'] for p in paths],
        'numTaskFinished': k, 'sumOfCost': validation['cost'], 'makespan': display_horizon,
        'actualPaths': action_paths, 'plannerPaths': action_paths.copy(), 'plannerTimes': [],
        'errors': [], 'events': [[[i, 0, 'assigned'], [i, cost, 'finished']] for i, cost in enumerate(costs)],
        'tasks': [[i, *goal] for i, goal in enumerate(goals)],
        'tv4': {'validation_source': 'independent_tv4', 'actual_makespan': validation['makespan'],
                'display_padding_steps': display_horizon-validation['makespan'],
                'solution_sha256': hashlib.sha256(Path(solution).read_bytes()).hexdigest()}}
    output_dir = Path(output_dir)
    map_file, plan_file = output_dir/'map.map', output_dir/'plan.json'
    inputs = {Path(instance).resolve(), Path(solution).resolve()}
    if paths_path is not None:
        inputs.add(Path(paths_path).resolve())
    if map_file.resolve() in inputs or plan_file.resolve() in inputs:
        raise ValueError('output files must not overwrite input files')
    output_dir.mkdir(parents=True, exist_ok=True)
    map_text = f'type octile\nheight {height}\nwidth {width}\nmap\n'
    map_text += '\n'.join(''.join('.' if c=='.' else '@' for c in row) for row in grid)+'\n'
    map_file.write_text(map_text, encoding='utf-8')
    plan_file.write_text(json.dumps(plan, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    return map_file.resolve(), plan_file.resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', default='build-team/tv4_cli')
    parser.add_argument('--instance', required=True)
    parser.add_argument('--solution', required=True)
    parser.add_argument('--output-dir', default='build-team/planviz')
    parser.add_argument('--paths')
    parser.add_argument('--paths-format', choices=['tv1', 'tv3', 'tv4'])
    args = parser.parse_args()
    try:
        map_file, plan_file = export_planviz(args.cli, args.instance, args.solution,
                                           args.output_dir, args.paths, args.paths_format)
        print(f'Map:  {map_file}\nPlan: {plan_file}')
    except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
        parser.exit(2, str(error)+'\n')


if __name__ == '__main__':
    main()
