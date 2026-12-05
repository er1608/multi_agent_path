from pathlib import Path
import json,subprocess,statistics,hashlib,platform,time,argparse
p=argparse.ArgumentParser();p.add_argument('--baseline',required=True);p.add_argument('--candidate',default='build-team/group_solver');p.add_argument('--output',default='build-team/optimization');a=p.parse_args()
root=Path.cwd();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
rows=[json.loads(x) for x in (root/'build-team/course-results/runs.jsonl').read_text().splitlines()]
cases=[]
for variant in ['cbs-earliest','cbs-first','cbs-cardinal','cbs-bypass']:
 cases+=sorted([r for r in rows if r['solver']==variant],key=lambda r:r['result']['runtime'],reverse=True)[:3]
records=[]
with (out/'runs.jsonl').open('w') as f:
 for ci,r in enumerate(cases):
  v=r['solver'];policy='earliest' if v=='cbs-bypass' else v[4:]
  args=['--map',str(root/'build-team/course-data'/(r['map']+'.map')),'--scen',str(root/'build-team/course-data'/f"{r['map']}-random-{r['scenario']}.scen"),'--agents',str(r['k']),'--solver','cbs','--conflict',policy,'--bypass','on' if v=='cbs-bypass' else 'off','--timeout','60']
  for repeat in range(3):
   pair={}
   for label in (['baseline','candidate'] if (repeat+ci)%2==0 else ['candidate','baseline']):
    binary=Path(getattr(a,label)).resolve();beg=time.perf_counter();run=subprocess.run([str(binary),*args],capture_output=True,text=True,timeout=65,check=True);res=json.loads(run.stdout)
    assert res['status']=='solved' and res['validity']
    record={'case':r['run_id'],'repeat':repeat,'version':label,'wall_s':time.perf_counter()-beg,'result':res};records.append(record);pair[label]=res;f.write(json.dumps(record)+'\n');f.flush()
   for key in ['paths','cost','makespan','hl_expanded','hl_generated','ll_calls','ll_expanded','bypass_accepted']:
    assert pair['baseline'][key]==pair['candidate'][key],(r['run_id'],key)
summary={'purpose':'Exploratory optimization measurement: 3 slowest historical cases per CBS variant, 3 repeats, alternating order; not an unbiased benchmark or a performance guarantee.','matched_runs':len(records)//2,'identical_paths_and_search_counts':True,'binaries':{k:hashlib.sha256(Path(getattr(a,k)).read_bytes()).hexdigest() for k in ['baseline','candidate']},'platform':platform.platform(),'memory_caveat':'ru_maxrss can include an inherited pre-exec high-water mark from the Python runner; these numbers do not establish a reduction in solver RSS.','variants':{}}
for variant in ['cbs-earliest','cbs-first','cbs-cardinal','cbs-bypass']:
 d={}
 for version in ['baseline','candidate']:
  selected=[r['result'] for r in records if variant in r['case'] and r['version']==version]
  d[version]={key:statistics.median(x[key] for x in selected) for key in ['runtime','runtime_detect_s','peak_memory_kb']}
 d['median_paired_runtime_speedup']=statistics.median(records[i]['result']['runtime']/records[i+1]['result']['runtime'] if records[i]['version']=='baseline' else records[i+1]['result']['runtime']/records[i]['result']['runtime'] for i in range(0,len(records),2) if variant in records[i]['case'])
 summary['variants'][variant]=d
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
