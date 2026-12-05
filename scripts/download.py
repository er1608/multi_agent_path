#!/usr/bin/env python3
"""Download original MovingAI data, keeping archive/file hashes and separate even dev scenarios."""
import argparse,hashlib,io,json,urllib.request,zipfile
from pathlib import Path

def fetch(config,destination):
    cfg=json.loads(Path(config).read_text());dest=Path(destination);dest.mkdir(parents=True,exist_ok=True)
    provenance=[]
    for name in cfg['maps']:
        for suffix in ['.map.zip','.map-scen-random.zip','.map-scen-even.zip']:
            archive_name=name+suffix;cache=dest/'archives'/archive_name;cache.parent.mkdir(exist_ok=True)
            url='https://movingai.com/benchmarks/mapf/'+archive_name
            if not cache.exists():
                request=urllib.request.Request(url,headers={'User-Agent':'AA-MAPF-course-reproduction/1.0'})
                with urllib.request.urlopen(request,timeout=60) as response:cache.write_bytes(response.read())
            raw=cache.read_bytes();provenance.append({'url':url,'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)})
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                for member in z.infolist():
                    basename=Path(member.filename.replace('\\','/')).name
                    if basename==name+'.map' or (basename.startswith(name+'-') and basename.endswith('.scen')):
                        (dest/basename).write_bytes(z.read(member))
        for sid in cfg['scenario_ids']:
            if not (dest/f'{name}-random-{sid}.scen').is_file():raise ValueError('missing scenario')
        print('Ready:',name,flush=True)
    files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dest.iterdir()) if p.suffix in ['.map','.scen']}
    (dest/'provenance.json').write_text(json.dumps({'archives':provenance,'files_sha256':files},indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',default='configs/course.json');p.add_argument('--output-dir',default='build-team/course-data');a=p.parse_args();fetch(a.config,a.output_dir)
