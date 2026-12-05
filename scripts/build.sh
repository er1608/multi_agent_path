#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
task_cxx_flags=""
task_link_flags=""
if command -v cmake >/dev/null && command -v g++ >/dev/null; then
    task_cxx="$(command -v g++)"
elif [[ -x /tmp/mapf-toolchain/root/usr/bin/g++-13 && -x /tmp/mapf-toolchain/root/usr/bin/cmake ]]; then
    task_toolchain=/tmp/mapf-toolchain/root
    export PATH="$task_toolchain/usr/bin:$PATH"
    export LD_LIBRARY_PATH="$task_toolchain/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    task_cxx="$task_toolchain/usr/bin/g++-13"
    task_cxx_flags="-I$task_toolchain/usr/include -I$task_toolchain/usr/include/x86_64-linux-gnu"
    task_link_flags="-L$task_toolchain/usr/lib/x86_64-linux-gnu"
else
    echo 'CMake, G++ and Make are required. On Ubuntu, run: sudo apt install build-essential cmake python3' >&2
    exit 1
fi
task_extra=()
if [[ "${1:-}" == "--integrations" ]]; then
    task_extra+=(-DTV4_WITH_TEAM=ON)
    if [[ -n "${TV4_DEPS_ROOT:-}" ]]; then
        task_extra+=(-DTV4_CORE_DIR="$TV4_DEPS_ROOT/mapf-cbs-core"
          -DTV4_TV3_DIR="$TV4_DEPS_ROOT/BTL-GTNC-TTrang/TV3_conflict_benchmark"
          -DTV4_TV2_DIR="$TV4_DEPS_ROOT/TV2_GTNC_TTrang/TV2_ecbs_focal")
    fi
elif [[ $# -gt 0 ]]; then
    echo "Usage: bash scripts/build.sh [--integrations]" >&2
    exit 2
else
    task_extra+=(-DTV4_WITH_TEAM=OFF)
fi
task_build_dir="${TV4_BUILD_DIR:-build}"
if [[ "${1:-}" == "--integrations" && -z "${TV4_BUILD_DIR:-}" ]]; then
    task_build_dir=build-team
fi
# Relocated checkouts cannot reuse a CMake cache carrying the old source path.
python3 - "$PWD" "$task_build_dir" <<'PY_CACHE'
from pathlib import Path
import shutil
import sys
source, build = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
cache = build/'CMakeCache.txt'
if cache.exists():
    homes = [line.split('=', 1)[1] for line in cache.read_text().splitlines()
             if line.startswith('CMAKE_HOME_DIRECTORY:INTERNAL=')]
    if homes and Path(homes[0]).resolve() != source:
        cache.unlink()
        shutil.rmtree(build/'CMakeFiles', ignore_errors=True)
PY_CACHE
cmake -S . -B "$task_build_dir" -DCMAKE_BUILD_TYPE=Release "${task_extra[@]}" \
    -DCMAKE_CXX_COMPILER="$task_cxx" \
    -DCMAKE_CXX_FLAGS="$task_cxx_flags" \
    -DCMAKE_EXE_LINKER_FLAGS="$task_link_flags"
cmake --build "$task_build_dir" -j 2
TV4_CLI="$(cd "$task_build_dir" && pwd)/tv4_cli" ctest --test-dir "$task_build_dir" --output-on-failure
