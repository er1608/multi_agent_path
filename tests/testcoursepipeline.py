import importlib.util,json,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def module(name):
    s=importlib.util.spec_from_file_location(name,ROOT/'scripts'/(name+'.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

class CoverageTests(unittest.TestCase):
    def test_coverage_budget_and_scenario_checks(self):
        cfg=json.loads((ROOT/'configs/course.json').read_text());runner=module('benchmark');runner.validate_config(cfg)
        for key,value in [('scenario_ids',[1,2]),('timeout',15),('workers',2),('maps',['one'])]:
            broken=dict(cfg);broken[key]=value
            with self.assertRaises(ValueError):runner.validate_config(broken)
    def test_technical_pass_does_not_fabricate_video_or_approval(self):
        checker=module('submission')
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);(d/'readiness.json').write_text(json.dumps({'all_automated_checks_passed':True,'benchmark_complete':True}))
            for f in ['report.pdf','report.tex','runs.csv','gaps.csv','paired_statistics.json','scaling.pdf','sensitivity.pdf','profiling.pdf','success.pdf']:(d/f).write_text('unit fixture')
            result=checker.check(d)
            self.assertTrue(result['technical_artifacts_complete']);self.assertFalse(result['submission_complete'])
            self.assertTrue(any('video' in item for item in result['pending']))
