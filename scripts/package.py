#!/usr/bin/env python3
"""Bundle group source, experiment results, and the technical report."""
import argparse,hashlib,json,zipfile
from pathlib import Path

def package(root,results,report,data,output):
    root,results,report,data,output=map(lambda p:Path(p).resolve(),[root,results,report,data,output])
    readiness=json.loads((report/'readiness.json').read_text())
    if not readiness.get('all_automated_checks_passed') or not readiness.get('benchmark_complete'):raise ValueError('technical evidence did not pass')
    items=[]
    for repo in ['multi_agent_path','mapf-cbs-core','TV2_GTNC_TTrang','BTL-GTNC-TTrang']:
        base=root/repo
        for p in sorted(base.rglob('*')):
            if not p.is_file() or p.is_symlink():continue
            rel=p.relative_to(base)
            if any(part in ['.git','__pycache__','results','bao_cao','.venv-planviz','.venv-report'] for part in rel.parts):continue
            if any(part.startswith('build') for part in rel.parts[:-1]):continue
            if rel.parts[:2]==('third_party','PlanViz') or p.suffix in ['.pyc','.png','.svg','.docx','.pdf','.mp4']:continue
            if repo=='BTL-GTNC-TTrang' and rel.parts[0]=='data':continue
            items.append((p,'AA/'+repo+'/'+str(rel)))
    for name in ['README.md','.gitmodules']:
        if (root/name).is_file():items.append((root/name,'AA/'+name))
    evidence = [(results,'evidence/results'),(report,'evidence/report'),(data,'evidence/movingai'),(results.parent/'paper-probe','evidence/paper-probe'),(results.parent/'optimization','evidence/optimization'),(results.parent/'pilot','evidence/pilot')]
    density = results.parent / 'density'
    completion = density / 'completion.json'
    if completion.is_file() and json.loads(completion.read_text()).get('complete') and (density / 'summary.csv').is_file():
        evidence.append((density, 'evidence/density'))
    for base, prefix in evidence:
        for p in sorted(base.rglob('*')):
            if not p.is_file() or p.suffix in ['.aux','.log','.out'] or 'archives' in p.relative_to(base).parts:continue
            items.append((p,prefix+'/'+str(p.relative_to(base))))
    output.parent.mkdir(parents=True,exist_ok=True)
    hashes={}
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for p,name in items:
            z.write(p,name);hashes[name]=hashlib.sha256(p.read_bytes()).hexdigest()
        z.writestr('SHA256SUMS.json',json.dumps(hashes,indent=2)+'\n')
        z.writestr('DELIVERY_STATUS.txt','Technical source, audited experiment logs and generated report are included.\n'
            'Real group video, approved names/contributions, and LMS deadline confirmation remain human requirements.\n'
            'After extraction, use AA/multi_agent_path/README.md. Rerun into a new output directory; historical binary hashes are intentionally frozen.\n')
    print(json.dumps({'archive':str(output),'files':len(items),'sha256':hashlib.sha256(output.read_bytes()).hexdigest()},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--aa-root',default='..');p.add_argument('--results',default='build-team/course-results');p.add_argument('--report',default='build-team/course-report');p.add_argument('--data',default='build-team/course-data');p.add_argument('--output',default='build-team/submission/AA-Topic9-technical.zip');a=p.parse_args()
    try:package(a.aa_root,a.results,a.report,a.data,a.output)
    except (ValueError,OSError,KeyError) as e:p.exit(2,str(e)+'\n')
