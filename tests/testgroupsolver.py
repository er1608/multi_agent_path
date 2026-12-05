import importlib.util,json,os,random,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CLI=Path(os.environ.get('TV4_CLI','build-team/tv4_cli')).resolve()
SOLVER=Path(os.environ.get('GROUP_SOLVER','build-team/group_solver')).resolve()

def module(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

class TV2FormatTests(unittest.TestCase):
    def test_non_square_xy_is_explicitly_converted(self):
        formats=module('formats')
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);inst=d/'input.instance';sol=d/'result.json'
            inst.write_text('TV2_MAPF 1\n2 3\n...\n...\nagents 1\n0 0 2 1\n')
            self.assertIn('0 0 1 2',formats.internal_instance(inst))
            for engine in ['tv2-cpp17','tv2-python-reference']:
                sol.write_text(json.dumps({'engine':engine,'status':'solved','cost':3,'paths':[[[0,0],[1,0],[2,0],[2,1]]]}))
                self.assertEqual(formats.normalized_solution(sol)['paths'],[[[0,0],[0,1],[0,2],[1,2]]])

@unittest.skipUnless(SOLVER.is_file() and CLI.is_file(),'build group_solver first')
class GroupSolverTests(unittest.TestCase):
    def call(self,exe,*args):
        p=subprocess.run([str(exe),*map(str,args)],capture_output=True,text=True,timeout=6)
        self.assertEqual(p.returncode,0,p.stderr+p.stdout);return json.loads(p.stdout)
    def test_independent_oracle_all_algorithms_and_bounds(self):
        rng=random.Random(20261205)
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'tiny.mapf'
            variants=[('cbs',1,p,b) for p in ['first','earliest','cardinal'] for b in ['off','on']]
            variants += [('ecbs',w,p,'off') for w in [1,1.01,1.05,1.1,1.2] for p in ['first','earliest']]
            for case in range(24):
                k=2 if case<16 else 3;starts=rng.sample(range(9),k);goals=rng.sample(range(9),k)
                f.write_text('3 3\n...\n...\n...\n'+str(k)+'\n'+'\n'.join(f'{s//3} {s%3} {g//3} {g%3}' for s,g in zip(starts,goals))+'\n')
                reference=self.call(CLI,'--mode','oracle','--instance',f);opt=reference['cost']
                for solver,w,p,b in variants:
                    r=self.call(SOLVER,'--instance',f,'--solver',solver,'--w',w,'--conflict',p,'--bypass',b,'--timeout',2)
                    self.assertEqual(r['status'],'solved',r);self.assertTrue(r['validity'])
                    self.assertLessEqual(opt,r['cost']);self.assertLessEqual(r['cost'],w*opt+1e-9)
                    self.assertLessEqual(r['certified_lb'],opt)
                    if w==1:self.assertEqual(r['cost'],opt)
                    if solver=='ecbs':
                        for cap in [1,2]:
                            q=self.call(SOLVER,'--instance',f,'--solver','ecbs','--w',w,'--max-nodes',cap,'--timeout',2)
                            self.assertIn(q['status'],['solved','resource_limit']);self.assertLessEqual(q['certified_lb'],opt)
    def test_future_goal_and_timeout_and_cap(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'case.mapf';f.write_text('2 3\n...\n#.#\n2\n0 1 0 1\n0 0 0 2\n')
            for solver in ['cbs','ecbs']:
                r=self.call(SOLVER,'--instance',f,'--solver',solver,'--w',1,'--timeout',1)
                self.assertEqual(r['cost'],4)
                cap=self.call(SOLVER,'--instance',f,'--solver',solver,'--w',1,'--max-nodes',1)
                self.assertEqual(cap['status'],'resource_limit');self.assertLessEqual(cap['certified_lb'],4)
            f.write_text('1 2\n..\n2\n0 0 0 1\n0 1 0 0\n')
            r=self.call(SOLVER,'--instance',f,'--solver','cbs','--timeout',.005)
            self.assertIn(r['status'],['timeout','resource_limit']);self.assertIsNone(r['cost'])
