#!/usr/bin/env python3
"""Build-only namespace isolation for TV3's conflict/MDD library."""
import argparse, hashlib, json
from pathlib import Path

def prepare(source, output):
    source,output=Path(source),Path(output)
    hashes={}
    for relative in ['include/mapf/types.hpp','include/mapf/conflict.hpp','include/mapf/mdd.hpp','src/conflict.cpp','src/mdd.cpp']:
        original=source/relative
        text=original.read_text()
        if text.count('namespace mapf {')!=1:
            raise ValueError('Review changed TV3 namespace: '+relative)
        text=text.replace('namespace mapf {','namespace tv3 {').replace('"mapf/','"tv3/')
        target=output/relative.replace('include/mapf/','include/tv3/')
        target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
        hashes[relative]=hashlib.sha256(original.read_bytes()).hexdigest()
    (output/'provenance.json').write_text(json.dumps({'source':str(source.resolve()),'sha256':hashes},indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('output');a=p.parse_args();prepare(a.source,a.output)
