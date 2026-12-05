#!/usr/bin/env python3
"""Small predeclared paper-aligned probe, separate from the 25-scenario course suite."""
import argparse,hashlib,json,resource,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import audit
from movingai import convert

def run(data,solver,validator,output):
    data,solver,validator,output=map(lambda p:Path(p).resolve(),[data,solver,validator,output]);output.mkdir(parents=True,exist_ok=True)
    cfg={'map':'random-32-32-20','agents':45,'scenario_ids':[1,2,3],'timeout':60,'max_nodes':50000,'memory_mb':768,
         'variants':[{'name':'cbs','solver':'cbs','w':1.0}]+[{'name':f'ecbs-{w:.2f}','solver':'ecbs','w':w} for w in [1.02,1.10,1.20]]}
    lock={**cfg,'solver_sha256':hashlib.sha256(solver.read_bytes()).hexdigest(),'validator_sha256':hashlib.sha256(validator.read_bytes()).hexdigest(),
          'inputs':{(data/(cfg['map']+'.map')).name:hashlib.sha256((data/(cfg['map']+'.map')).read_bytes()).hexdigest(),
                    **{f'{cfg["map"]}-random-{i}.scen':hashlib.sha256((data/f'{cfg["map"]}-random-{i}.scen').read_bytes()).hexdigest() for i in cfg['scenario_ids']}}}
    fp=hashlib.sha256(json.dumps(lock,sort_keys=True).encode()).hexdigest();manifest=output/'manifest.json'
    if manifest.exists() and json.loads(manifest.read_text())['fingerprint']!=fp:raise ValueError('probe inputs changed; choose a new output directory')
    manifest.write_text(json.dumps({'fingerprint':fp,'config':cfg,'lock':lock,'purpose':'Exploratory 3-scenario probe; not the paper 25-scenario replication. Agent count and weights selected from paper Section 3 before this probe.'},indent=2)+'\n')
    log=output/'runs.jsonl';done={}
    if log.exists():
        for line in log.read_text().splitlines():
            r=json.loads(line)
            if r['fingerprint']!=fp:raise ValueError('probe checkpoint mismatch')
            done[r['run_id']]=r
    def limit():
        size=cfg['memory_mb']*1024*1024;resource.setrlimit(resource.RLIMIT_AS,(size,size))
    with log.open('a') as destination:
        for sid in cfg['scenario_ids']:
            map_file=data/(cfg['map']+'.map');scen=data/f'{cfg["map"]}-random-{sid}.scen';instance=output/f's{sid}.mapf'
            instance.write_text(convert(map_file,scen,cfg['agents']))
            for v in cfg['variants']:
                key=f'{sid}|{v["name"]}'
                if key in done:continue
                began=time.perf_counter()
                try:
                    p=subprocess.run([str(solver),'--map',str(map_file),'--scen',str(scen),'--agents',str(cfg['agents']),
                        '--solver',v['solver'],'--w',str(v['w']),'--timeout',str(cfg['timeout']),'--max-nodes',str(cfg['max_nodes'])],
                        capture_output=True,text=True,timeout=cfg['timeout']+5,preexec_fn=limit)
                    result=json.loads(p.stdout or p.stderr)
                except subprocess.TimeoutExpired:result={'status':'error','message':'process exceeded solver time limit and grace'}
                audit_result=None
                if result.get('status')=='solved':
                    file=output/'last_solution.json';file.write_text(json.dumps(result))
                    audit_result=audit(validator,instance,file,w=v['w'])
                    if audit_result['validation']['validity'] is not True or audit_result['reported_cost_matches'] is not True:result['status']='invalid'
                    if result.get('runtime',cfg['timeout'])>=cfg['timeout']:result['status']='timeout'
                r={'run_id':key,'fingerprint':fp,'scenario':sid,'solver':v['name'],'w':v['w'],'status':result['status'],
                   'wall_time':time.perf_counter()-began,'result':result,'independent_audit':audit_result}
                destination.write(json.dumps(r)+'\n');destination.flush();done[key]=r
                print(key,r['status'],round(result.get('runtime',r['wall_time']),3),flush=True)
    counts={name:{s:sum(r['solver']==name and r['status']==s for r in done.values()) for s in sorted({r['status'] for r in done.values()})} for name in [v['name'] for v in cfg['variants']]}
    summary={'complete':len(done)==12,'runs':len(done),'counts':counts,'config':cfg,'fingerprint':fp,
             'limitations':['Three scenarios only; no claim of reproducing the paper 25-scenario statistics.','No author EECBS code was run.','Memory and node budgets differ from the paper; resource_limit is not timeout.']}
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');return summary
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',default='build-team/course-data');p.add_argument('--solver',default='build-team/group_solver');p.add_argument('--validator',default='build-team/tv4_cli');p.add_argument('--output-dir',default='build-team/paper-probe');a=p.parse_args()
    try:print(json.dumps(run(a.data,a.solver,a.validator,a.output_dir),indent=2))
    except (ValueError,OSError,KeyError) as e:p.exit(2,str(e)+'\n')
