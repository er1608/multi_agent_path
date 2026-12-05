#!/usr/bin/env python3
"""Compatibility copy for TV4 builds; upstream remains untouched."""
import shutil, sys
from pathlib import Path
source, output = map(Path, sys.argv[1:])
shutil.copytree(source, output, dirs_exist_ok=True, ignore=shutil.ignore_patterns('.git', 'build*', '__pycache__', 'results'))
p = output / 'src/instance_io.cpp'
data = p.read_bytes().replace(b'line.find_first_not_of(" \t\r")', b'line.find_first_not_of(" \\t\\r")')
p.write_bytes(data)
