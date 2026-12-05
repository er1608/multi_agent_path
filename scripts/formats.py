"""Explicit adapters for TV1/TV3 formats; all normalized positions are row,col."""
import json
import re
from pathlib import Path


def movingai_grid(path):
    lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
    if len(lines) < 5 or lines[0].strip() != 'type octile' or lines[3].strip() != 'map':
        raise ValueError('invalid MovingAI map header')
    if lines[1].split()[0] != 'height' or lines[2].split()[0] != 'width':
        raise ValueError('invalid map dimensions header')
    h, w = int(lines[1].split()[1]), int(lines[2].split()[1])
    grid = lines[4:]
    if h <= 0 or w <= 0 or len(grid) != h or any(len(row) != w for row in grid):
        raise ValueError('invalid map dimensions')
    if any(c not in '.GS@OTW' for row in grid for c in row):
        raise ValueError('unsupported terrain')
    return [''.join('.' if c in '.GS' else '#' for c in row) for row in grid]


def internal_instance(path):
    path = Path(path)
    text = path.read_text(encoding='utf-8-sig')
    fields = text.split()
    if fields[:2] == ['TV2_MAPF', '1']:
        h, w = int(fields[2]), int(fields[3])
        grid = fields[4:4+h]
        offset = 4+h
        if h<=0 or w<=0 or len(grid)!=h or any(len(row)!=w for row in grid) or fields[offset]!='agents':
            raise ValueError('invalid TV2 instance')
        k=int(fields[offset+1]); coordinates=fields[offset+2:]
        if k<=0 or len(coordinates)!=4*k: raise ValueError('invalid TV2 agent count')
        normalized=[''.join('.' if c in '.GS' else '#' for c in row) for row in grid]
        agents=[]
        for i in range(k):
            sx,sy,gx,gy=map(int,coordinates[4*i:4*i+4]);agents.append(f'{sy} {sx} {gy} {gx}')
        return '\n'.join([f'{h} {w}',*normalized,str(k),*agents])+'\n'
    if fields[:2] != ['mapf-instance', '1']:
        return text
    if len(fields) < 6 or fields[2] != 'map' or fields[4] != 'agents':
        raise ValueError('invalid TV3 instance header')
    map_name = fields[3].replace('\\', '/')
    grid = movingai_grid(path.parent / map_name)
    k = int(fields[5])
    if k <= 0 or len(fields) != 6+4*k:
        raise ValueError('invalid TV3 agent count')
    agents = []
    for i in range(k):
        sx, sy, gx, gy = map(int, fields[6+4*i:10+4*i])
        agents.append(f'{sy} {sx} {gy} {gx}')
    return '\n'.join([f'{len(grid)} {len(grid[0])}', *grid, str(k), *agents])+'\n'


def path_file(path, fmt):
    text = Path(path).read_text(encoding='utf-8-sig')
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    paths = []
    if fmt == 'tv1':
        header = lines.pop(0).split() if lines else []
        if len(header) != 2 or header[0] != 'agents' or int(header[1]) != len(lines):
            raise ValueError('TV1 path header must be agents K')
        for i, line in enumerate(lines):
            fields = line.split()
            if not fields or fields[0] != str(i) or len(fields) < 2:
                raise ValueError('TV1 agent order/path is invalid')
            coords = []
            for token in fields[1:]:
                match = re.fullmatch(r'(-?\d+),(-?\d+)', token)
                if not match:
                    raise ValueError('TV1 coordinate must be x,y')
                x, y = map(int, match.groups())
                coords.append([y, x])
            paths.append(coords)
    elif fmt == 'tv3':
        for i, line in enumerate(lines):
            match = re.fullmatch(r'agent\s+(\d+):\s*(.*)', line)
            if not match or int(match[1]) != i:
                raise ValueError('TV3 path must start with agent i:')
            body = match[2]
            pairs = re.findall(r'\((-?\d+),\s*(-?\d+)\)', body)
            if not pairs or re.sub(r'\((-?\d+),\s*(-?\d+)\)', '', body).strip():
                raise ValueError('invalid TV3 coordinate text')
            paths.append([[int(y), int(x)] for x, y in pairs])
    elif fmt == 'tv4':
        fields = text.split()
        if not fields:
            raise ValueError('empty path file')
        k, offset = int(fields[0]), 1
        if k <= 0:
            raise ValueError('invalid path count')
        for _ in range(k):
            length = int(fields[offset]); offset += 1
            if length <= 0 or offset+2*length > len(fields):
                raise ValueError('invalid path length')
            paths.append([[int(fields[offset+2*t]), int(fields[offset+2*t+1])] for t in range(length)])
            offset += 2*length
        if offset != len(fields):
            raise ValueError('trailing path data')
    else:
        raise ValueError('choose tv1, tv3, or tv4 path format')
    return paths


def normalized_solution(path, paths_path=None, fmt=None, width=None):
    raw = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    data = raw.get('result', raw)
    if not isinstance(data, dict):
        raise ValueError('result must be a JSON object')
    data = dict(data)
    data['status'] = {'success': 'solved', 'no_solution': 'infeasible', 'memout': 'resource_limit'}.get(data.get('status'), data.get('status'))
    if 'cost' not in data:
        data['cost'] = data.get('soc')
    if paths_path is not None:
        if fmt is None:
            raise ValueError('choose --paths-format explicitly')
        data['paths'] = path_file(paths_path, fmt)
    elif data.get('paths_format') == 'xy' or (not data.get('paths_format') and data.get('engine') in {'tv2-cpp17','tv2-python-reference'}):
        paths=data.get('paths')
        if not isinstance(paths,list) or any(not isinstance(p,list) or any(not isinstance(v,list) or len(v)!=2 for v in p) for p in paths):
            raise ValueError('invalid xy paths')
        data['paths']=[[[y,x] for x,y in p] for p in paths]
    elif data.get('paths_format', 'row_col') == 'cell_id':
        if width is None or width <= 0:
            raise ValueError('cell-id paths require map width')
        if any(type(v) is not int or v < 0 for p in data.get('paths', []) for v in p):
            raise ValueError('invalid cell id')
        data['paths'] = [[[v//width, v % width] for v in p] for p in data.get('paths', [])]
    elif data.get('paths_format', 'row_col') != 'row_col':
        raise ValueError('unknown JSON paths_format')
    return data
