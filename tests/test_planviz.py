import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = Path(os.environ.get('TV4_CLI', 'build/tv4_cli')).resolve()
spec = importlib.util.spec_from_file_location('export_planviz', ROOT/'scripts/export_planviz.py')
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)


@unittest.skipUnless(CLI.is_file(), 'build tv4_cli first')
class PlanVizTests(unittest.TestCase):
    def export(self, directory, instance_text, solution):
        instance, result = directory/'input.mapf', directory/'result.json'
        instance.write_text(instance_text)
        result.write_text(json.dumps(solution))
        map_file, plan_file = exporter.export_planviz(CLI, instance, result, directory/'out')
        return map_file.read_text(), json.loads(plan_file.read_text())

    def test_classic_loader_directions_and_goal_excursion(self):
        with tempfile.TemporaryDirectory() as d:
            map_text, plan = self.export(Path(d), '2 2\n..\n..\n1\n0 0 0 0\n',
                {'status': 'solved', 'cost': 4, 'paths': [[[0,0], [0,1], [1,1], [1,0], [0,0]]]})
            self.assertEqual(plan['actualPaths'], ['R,U,L,D'])
            self.assertEqual(plan['sumOfCost'], 4)
            self.assertEqual(plan['makespan'], 4)
            self.assertEqual(plan['events'], [[[0,0,'assigned'], [0,4,'finished']]])
            self.assertEqual(plan['start'], [[0,0,'N/A']])
            self.assertIn('height 2\nwidth 2', map_text)
            self.assertEqual(plan['tv4']['validation_source'], 'independent_tv4')

    def test_short_path_padding(self):
        with tempfile.TemporaryDirectory() as d:
            _, plan = self.export(Path(d), '2 3\n...\n...\n2\n0 0 0 0\n1 2 1 0\n',
                {'status': 'success', 'cost': 2, 'paths': [[[0,0]], [[1,2], [1,1], [1,0]]]})
            self.assertEqual(plan['actualPaths'], ['W,W', 'L,L'])
            self.assertEqual(plan['tasks'], [[0,0,0], [1,1,0]])
            self.assertEqual(plan['sumOfCost'], 2)

    def test_zero_makespan_display_wait(self):
        with tempfile.TemporaryDirectory() as d:
            _, plan = self.export(Path(d), '1 1\n.\n1\n0 0 0 0\n',
                {'status': 'solved', 'cost': 0, 'paths': [[[0,0], [0,0]]]})
            self.assertEqual(plan['actualPaths'], ['W'])
            self.assertEqual(plan['tv4']['actual_makespan'], 0)
            self.assertEqual(plan['makespan'], 1)
            self.assertEqual(plan['sumOfCost'], 0)

    def test_invalid_path_or_cost_refused(self):
        for cost, path in [(2, [[0,0], [1,1]]), (9, [[0,0], [0,1], [1,1]])]:
            with self.subTest(cost=cost), tempfile.TemporaryDirectory() as d:
                d = Path(d)
                with self.assertRaises(ValueError):
                    self.export(d, '2 2\n..\n..\n1\n0 0 1 1\n',
                                {'status': 'solved', 'cost': cost, 'paths': [path]})
                self.assertFalse((d/'out').exists())
