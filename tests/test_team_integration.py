import importlib.util
import itertools
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CBS = Path(os.environ['TV4_CBS']).resolve() if os.environ.get('TV4_CBS') else None
CLI = Path(os.environ.get('TV4_CLI', 'build/tv4_cli')).resolve()


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/'scripts'/(name+'.py'))
    out = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(out)
    return out


class FormatTests(unittest.TestCase):
    def test_tv1_tv3_paths_and_inst(self):
        formats = script('team_formats')
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d/'tiny.map').write_text('type octile\nheight 2\nwidth 3\nmap\n.S.\n.W.\n')
            (d/'tiny.inst').write_text('mapf-instance 1\nmap tiny.map\nagents 1\n0 0 2 1\n')
            text = formats.internal_instance(d/'tiny.inst')
            self.assertIn('...\n.#.', text)
            self.assertIn('0 0 1 2', text)
            (d/'one.paths').write_text('agents 1\n0 0,0 1,0 2,0 2,1\n')
            expected = [[[0, 0], [0, 1], [0, 2], [1, 2]]]
            self.assertEqual(formats.path_file(d/'one.paths', 'tv1'), expected)
            (d/'three.paths').write_text('agent 0: (0,0) (1,0) (2,0) (2,1)\n')
            self.assertEqual(formats.path_file(d/'three.paths', 'tv3'), expected)
            (d/'one.json').write_text(json.dumps({'status': 'solved', 'soc': 3}))
            norm = formats.normalized_solution(d/'one.json', d/'one.paths', 'tv1')
            self.assertEqual(norm['cost'], 3)
            self.assertEqual(norm['paths'], expected)
            (d/'bad.paths').write_text('agent 0: (0,0) garbage\n')
            with self.assertRaises(ValueError):
                formats.path_file(d/'bad.paths', 'tv3')

    def test_patch_fails_closed(self):
        patch = script('prepare_tv3_bypass')
        with self.assertRaises(ValueError):
            patch.replace_once('changed source', 'missing anchor', 'replacement')


@unittest.skipUnless(CBS and CBS.is_file(), 'build --integrations to test TV3 CBS')
class TeamIntegrationTests(unittest.TestCase):
    def invoke(self, exe, *args):
        process = subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True, timeout=5)
        self.assertEqual(process.returncode, 0, process.stderr)
        return json.loads(process.stdout)

    def test_two_agent_optimality_all_policies_and_bypass(self):
        accepted = 0
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d/'tiny.map').write_text('type octile\nheight 2\nwidth 2\nmap\n..\n..\n')
            for starts in itertools.permutations(range(4), 2):
                for goals in itertools.permutations(range(4), 2):
                    agents = [(s//2, s % 2, g//2, g % 2) for s, g in zip(starts, goals)]
                    (d/'tiny.mapf').write_text('2 2\n..\n..\n2\n'+'\n'.join(' '.join(map(str, p)) for p in agents)+'\n')
                    expected = self.invoke(CLI, '--mode', 'oracle', '--instance', d/'tiny.mapf')
                    (d/'tiny.inst').write_text('mapf-instance 1\nmap tiny.map\nagents 2\n'+
                        '\n'.join(f'{sc} {sr} {gc} {gr}' for sr, sc, gr, gc in agents)+'\n')
                    for policy in ('first', 'earliest', 'cardinal'):
                        for bypass in ('off', 'on'):
                            result = self.invoke(CBS, '--instance', d/'tiny.inst', '--conflict', policy,
                                                 '--bypass', bypass, '--timeout', 1)
                            self.assertEqual(result['status'], 'success')
                            self.assertTrue(result['validity'])
                            self.assertEqual(result['validation_source'], 'independent_tv4')
                            self.assertEqual(result['cost'], expected['cost'], (starts, goals, policy, bypass))
                            accepted += result['bypass_accepted']
            self.assertGreater(accepted, 0, 'Bypass branch was not exercised')

    def test_goal_excursion_and_paths_audit(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d/'goal.map').write_text('type octile\nheight 2\nwidth 3\nmap\n...\n@.@\n')
            (d/'goal.inst').write_text('mapf-instance 1\nmap goal.map\nagents 2\n1 0 1 0\n0 0 2 0\n')
            result = self.invoke(CBS, '--instance', d/'goal.inst', '--bypass', 'on', '--conflict', 'cardinal')
            self.assertEqual(result['cost'], 4)
            self.assertTrue(result['validity'])
            (d/'result.json').write_text(json.dumps(result))
            audit = script('audit_solution').audit(CLI, d/'goal.inst', d/'result.json', True, w=1)
            self.assertTrue(audit['reported_cost_matches'])
            self.assertTrue(audit['bounded_suboptimality_verified'])

    def test_resource_and_rejected_ecbs(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d/'line.map').write_text('type octile\nheight 1\nwidth 2\nmap\n..\n')
            (d/'line.inst').write_text('mapf-instance 1\nmap line.map\nagents 2\n0 0 1 0\n1 0 0 0\n')
            result = self.invoke(CBS, '--instance', d/'line.inst', '--timeout', .01, '--bypass', 'on')
            self.assertEqual(result['status'], 'timeout')
            self.assertFalse(result['validity'])
            process = subprocess.run([str(CBS), '--instance', str(d/'line.inst'), '--solver', 'ecbs'],
                                     capture_output=True, text=True)
            self.assertEqual(process.returncode, 2)


class LegacyResultsTests(unittest.TestCase):
    def test_unverified_legacy_never_becomes_independent(self):
        adapter = script('analyze_tv3_results')
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            records = []
            for solver in ('A', 'B'):
                records.append({'run_id': 'x|'+solver+'|0', 'instance_id': 'x', 'seed': 0,
                    'solver_name': solver, 'map': 'test', 'k': 2, 'timeout_s': 60,
                    'returncode': 0, 'runner_status': 'ok', 'mode': 'throughput', 'workers': 3,
                    'result': {'status': 'success', 'valid': True, 'cost': 4, 'runtime': 1}})
            source = d/'legacy.jsonl'
            source.write_text('\n'.join(json.dumps(r) for r in records)+'\n{broken\n')
            report = adapter.analyze_legacy(source, d/'report')
            self.assertEqual(report['independently_validated_runs'], 0)
            self.assertEqual(report['runs_latest'], 2)
            self.assertEqual(len(report['malformed_lines']), 1)
            self.assertEqual(report['comparisons_by_map_k'][0]['statistics']['evidence_level'],
                             'solver_self_reported_no_paths')
