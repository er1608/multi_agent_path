#!/usr/bin/env python3
"""Separate verified technical artifacts from the human requirements of the course submission."""
import argparse,json,math,subprocess
from pathlib import Path

def check(report,contributions=None,video=None):
    report=Path(report);ready=json.loads((report/'readiness.json').read_text())
    missing=[]
    if not ready.get('all_automated_checks_passed') or not ready.get('benchmark_complete'):missing.append('automated experiment audit has not passed')
    for name in ['report.pdf','report.tex','runs.csv','gaps.csv','paired_statistics.json','scaling.pdf','sensitivity.pdf','profiling.pdf','success.pdf']:
        if not (report/name).is_file():missing.append('missing technical artifact: '+name)
    technical=not missing
    contributor_data=None
    if contributions:
        contributor_data=json.loads(Path(contributions).read_text());members=contributor_data.get('members',[])
        if len(members)!=4 or any(not m.get('name','').strip() or m.get('confirmed') is not True for m in members):missing.append('four named members must each confirm their contribution')
        if len(members)!=4 or any(type(m.get('percent')) not in (int,float) or not math.isfinite(m['percent']) or m['percent']<0 for m in members) or abs(sum(m.get('percent',0) for m in members)-100)>1e-9:missing.append('confirmed contribution percentages must total 100')
        if not contributor_data.get('leader','').strip() or contributor_data.get('leader') not in {m.get('name') for m in members}:missing.append('team leader is not specified')
    else:missing.append('confirmed member names, contribution percentages and leader are missing')
    duration=None
    if video and Path(video).is_file():
        process=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(video)],capture_output=True,text=True)
        if process.returncode:missing.append('cannot inspect video duration')
        else:
            duration=float(process.stdout)
            if not 20*60<=duration<=25*60:missing.append('video duration must be 20-25 minutes')
        if not contributor_data or contributor_data.get('video_review',{}).get('each_member_at_least_four_minutes_with_visible_name') is not True:
            missing.append('team must review each speaker duration and visible name; duration alone does not establish this')
    else:missing.append('real group presentation video is missing')
    if not contributor_data or contributor_data.get('lms_deadline_confirmed') is not True:missing.append('leader must confirm LMS deadline against exam date')
    return {'technical_artifacts_complete':technical,'submission_complete':not missing,'video_seconds':duration,'pending':missing}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report-dir',default='build-team/course-report');p.add_argument('--contributions');p.add_argument('--video');p.add_argument('--require-final',action='store_true');a=p.parse_args()
    try:
        result=check(a.report_dir,a.contributions,a.video);print(json.dumps(result,indent=2));raise SystemExit(2 if a.require_final and not result['submission_complete'] else 0)
    except (ValueError,OSError,KeyError) as e:p.exit(2,str(e)+'\n')
