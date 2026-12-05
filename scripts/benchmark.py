#!/usr/bin/env python3
"""Sequential, checkpointed MovingAI experiment with saved paths and external TV4 validation."""
import argparse,csv,datetime,hashlib,json,os,platform,re,resource,subprocess,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from movingai import convert

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def validate_config(cfg):
    if len(set(cfg['maps']))<3 or sorted(set(cfg['levels']))!=cfg['levels'] or len(cfg['levels'])<2 or min(cfg['levels'])<1:
        raise ValueError('need >=3 maps and increasing agent levels')
    if cfg.get('profile') == 'pilot':
        if cfg['scenario_ids'] != [1] or cfg['timeout'] != 3 or cfg['workers'] != 1:
            raise ValueError('pilot requires scenario 1, timeout 3, one worker')
    elif sorted(cfg['scenario_ids'])!=list(range(1,26)) or cfg['timeout']!=60 or cfg['workers']!=1:
        raise ValueError('official coverage requires all 25 scenarios, timeout 60, one worker')
    names=[s['name'] for s in cfg['solvers']]
    if len(set(names))!=len(names):raise ValueError('duplicate solver names')

def run(config,data,solver,validator,output,limit=None):
    config,data,solver,validator,output=map(lambda x:Path(x).resolve(),[config,data,solver,validator,output])
    cfg=json.loads(config.read_text());validate_config(cfg)
    output.mkdir(parents=True,exist_ok=True);instances=output/'instances';instances.mkdir(exist_ok=True)
    jobs=[];inputs={}
    for name in cfg['maps']:
        map_file=data/(name+'.map');inputs[map_file.name]=sha(map_file)
        for sid in cfg['scenario_ids']:
            scen=data/f'{name}-random-{sid}.scen';inputs[scen.name]=sha(scen)
            for k in cfg['levels']:
                iid=f'{name}-random-{sid}-k{k}';file=instances/(iid+'.mapf')
                text=convert(map_file,scen,k)
                if file.exists() and file.read_text()!=text:raise ValueError('cached instance changed')
                file.write_text(text)
                jobs.append({'instance_id':iid,'map':name,'scenario':sid,'k':k,'map_file':str(map_file),'scen_file':str(scen),'instance':str(file)})
    lock={'config_sha256':sha(config),'solver_sha256':sha(solver),'validator_sha256':sha(validator),'inputs':inputs}
    fingerprint=hashlib.sha256(json.dumps(lock,sort_keys=True).encode()).hexdigest()
    manifest=output/'manifest.json'
    if manifest.exists() and json.loads(manifest.read_text())['fingerprint']!=fingerprint:
        raise ValueError('input/config/binary changed: choose a new output directory')
    manifest.write_text(json.dumps({'fingerprint':fingerprint,'lock':lock,'config':cfg,'instances':jobs},indent=2)+'\n')
    cpu_info=Path('/proc/cpuinfo').read_text() if Path('/proc/cpuinfo').exists() else ''
    cpu_model=next((line.split(':',1)[1].strip() for line in cpu_info.splitlines() if line.startswith('model name')),platform.processor())
    metadata={'platform':platform.platform(),'cpu_model':cpu_model,'logical_cpus':os.cpu_count(),
        'ram':Path('/proc/meminfo').read_text().splitlines()[0] if Path('/proc/meminfo').exists() else None,
        'python':platform.python_version(),'workers':1,'mode':'controlled','memory_mb':cfg['memory_mb'],
        'max_nodes':cfg['max_nodes'],'timeout_seconds':cfg['timeout'],'seed':cfg['seed'],'build_type':'Release',
        'fingerprint':fingerprint,'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'timing':'solver-reported search time; external validation is timed separately; wall time is retained',
        'source_note': 'Original MovingAI random scenarios. ' + cfg.get('selection', '')}
    compiler_files=list((solver.parent/'CMakeFiles').glob('*/CMakeCXXCompiler.cmake'))
    build_info={'cpp_standard':17,'build_type':'Release'}
    if compiler_files:
        text=compiler_files[0].read_text()
        for key in ['CMAKE_CXX_COMPILER_ID','CMAKE_CXX_COMPILER_VERSION']:
            match=re.search(r'set\('+key+r' "([^"\n]+)"\)',text)
            if match:build_info[key]=match.group(1)
    flags=solver.parent/'CMakeFiles/group_solver.dir/flags.make'
    if flags.exists():
        build_info['flags']=next((line.split('=',1)[1].strip() for line in flags.read_text().splitlines() if line.startswith('CXX_FLAGS =')),None)
    metadata['compiler']=build_info
    metadata_path=output/'metadata.json'
    if not metadata_path.exists():metadata_path.write_text(json.dumps(metadata,indent=2)+'\n')
    else:
        saved=json.loads(metadata_path.read_text())
        if 'compiler' not in saved:
            saved['compiler']=build_info
            saved['compiler_metadata_source']='Supplemented from the matching binary build directory; measured runtimes unchanged.'
            metadata_path.write_text(json.dumps(saved,indent=2)+'\n')
    raw=output/'runs.jsonl';done=set()
    if raw.exists():
        for line in raw.read_text().splitlines():
            record=json.loads(line)
            if record['fingerprint']!=fingerprint:raise ValueError('checkpoint fingerprint mismatch')
            if record['run_id'] in done:raise ValueError('duplicate completed run')
            done.add(record['run_id'])
    planned=len(jobs)*len(cfg['solvers']);executed=0
    def memory_limit():
        size=cfg['memory_mb']*1024*1024;resource.setrlimit(resource.RLIMIT_AS,(size,size))
    with raw.open('a') as destination:
        for index,job in enumerate(jobs):
            order=cfg['solvers'][index%len(cfg['solvers']):]+cfg['solvers'][:index%len(cfg['solvers'])]
            for variant in order:
                key=job['instance_id']+'|'+variant['name']+'|'+str(cfg['seed'])
                if key in done:continue
                if limit is not None and executed>=limit:return {'planned':planned,'completed':len(done),'complete':False}
                cmd=[str(solver),'--map',job['map_file'],'--scen',job['scen_file'],'--agents',str(job['k']),
                    '--solver',variant['solver'],'--w',str(variant['w']),'--conflict',variant['conflict'],'--bypass',variant['bypass'],
                    '--timeout',str(cfg['timeout']),'--seed',str(cfg['seed']),'--max-nodes',str(cfg['max_nodes'])]
                began=time.perf_counter();runner='ok';stderr='';code=None
                try:
                    p=subprocess.run(cmd,capture_output=True,text=True,timeout=cfg['timeout']+5,preexec_fn=memory_limit)
                    code=p.returncode;stderr=p.stderr[-1000:]
                    try:result=json.loads(p.stdout or p.stderr)
                    except ValueError:result={'status':'error','message':'non-JSON solver output'};runner='crash'
                except subprocess.TimeoutExpired:
                    result={'status':'error','message':'solver exceeded timeout plus process grace'};runner='killed'
                wall=time.perf_counter()-began;status=result.get('status','error');validation=None;validation_runtime=0
                if status=='solved':
                    vb=time.perf_counter()
                    with tempfile.TemporaryDirectory() as d:
                        paths=Path(d)/'paths.txt';values=result.get('paths',[])
                        lines=[str(len(values))]
                        for path in values:lines.append(' '.join(map(str,[len(path),*(c for pair in path for c in pair)])))
                        paths.write_text('\n'.join(lines)+'\n')
                        p=subprocess.run([str(validator),'--mode','validate','--instance',job['instance'],'--paths',str(paths)],capture_output=True,text=True,timeout=30)
                        validation=json.loads(p.stdout or p.stderr)
                    validation_runtime=time.perf_counter()-vb
                    if validation.get('validity') is not True or validation.get('cost')!=result.get('cost'):status='invalid'
                    elif validation.get('makespan')!=result.get('makespan'):status='invalid'
                    elif result.get('runtime',cfg['timeout'])>=cfg['timeout']:status='timeout'
                record={**{k:job[k] for k in ['instance_id','map','scenario','k']},'run_id':key,'solver':variant['name'],
                    'w':variant['w'],'fingerprint':fingerprint,'status':status,'runner_status':runner,'returncode':code,
                    'wall_time':wall,'validation_runtime':validation_runtime,'external_validation':validation,'result':result,'stderr':stderr}
                destination.write(json.dumps(record,allow_nan=False)+'\n');destination.flush();done.add(key);executed+=1
                if len(done)%25==0 or len(done)==planned:print(f'{len(done)}/{planned}: {job["map"]} k={job["k"]} {variant["name"]} {status}',flush=True)
    summary={'planned':planned,'completed':len(done),'complete':len(done)==planned,'fingerprint':fingerprint}
    (output/'completion.json').write_text(json.dumps(summary,indent=2)+'\n');return summary
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',default='configs/course.json');p.add_argument('--data',default='build-team/course-data');p.add_argument('--solver',default='build-team/group_solver');p.add_argument('--validator',default='build-team/tv4_cli');p.add_argument('--output-dir',default='build-team/course-results');p.add_argument('--limit',type=int);a=p.parse_args()
    try:print(json.dumps(run(a.config,a.data,a.solver,a.validator,a.output_dir,a.limit),indent=2))
    except (ValueError,OSError,KeyError,subprocess.TimeoutExpired) as e:p.exit(2,str(e)+'\n')
