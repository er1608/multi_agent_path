# MAPF — Member 4

Member 4 handles path validation, optimal solutions for small instances, lower
bounds, result analysis, and CBS Bypass integration. The tools use C++17 and Python.
Desktop visualization uses [PlanViz](https://github.com/MAPF-Competition/PlanViz).

## Requirements

Ubuntu 24.04, a C++17 compiler, Make, CMake >=3.21 for team integration (>=3.16 standalone),
and Python >=3.10. The TV4 scripts use only the Python standard library.
PlanViz has its own Python environment and dependencies.

```bash
sudo apt update
sudo apt install build-essential cmake git python3 python3-venv python3-tk
```

Run all commands below from this repository's root. Generated files stay in ignored
`build/` or `build-team/` directories.

## Quick start

```bash
bash scripts/build.sh
./build/tv4_cli --mode oracle --instance data/tiny.mapf --output build/solution.json
python3 scripts/audit.py --cli build/tv4_cli \
  --instance data/tiny.mapf --solution build/solution.json --oracle --w 1
```

The build script compiles the project and runs CTest. The example has optimal
SOC 4 and makespan 2. `data/leavegoal.mapf` requires an agent to leave its goal
and return; `data/swap.mapf` is infeasible on a one-cell-wide corridor.

## Install and run PlanViz

PlanViz is an offline desktop viewer from the League of Robot Runners competition.
The exporter is tested against this specific upstream commit:

```bash
git clone https://github.com/MAPF-Competition/PlanViz.git third_party/PlanViz
git -C third_party/PlanViz checkout d89952442e1aba284804e2fc4f02705194b886c2
python3 -m venv .venv-planviz
.venv-planviz/bin/python -m pip install -r third_party/PlanViz/requirements.txt
```

Export the quick-start solution, then launch the viewer:

```bash
python3 scripts/planviz.py --cli build/tv4_cli \
  --instance data/tiny.mapf --solution build/solution.json \
  --output-dir build/planviz

.venv-planviz/bin/python third_party/PlanViz/script/run.py \
  --map build/planviz/map.map --plan build/planviz/plan.json
```

Use **Play/Pause**, **Next/Prev**, and **Reset** to inspect agent movements.
PlanViz requires a graphical desktop. If Tk is missing, install `python3-tk` and
check `.venv-planviz/bin/python -m tkinter`. A display error means the terminal has
no graphical session; use a desktop terminal or configure display forwarding.

The exporter validates paths and the reported SOC before writing files. It accepts
TV4 `.mapf` and TV3 `.inst` inputs and produces a normalized MovingAI map plus
PlanViz's classic `2023 LoRR` / `MAPF` JSON format. It preserves four-directional
moves and waits without adding robot rotations. A zero-makespan solution gets one
display-only wait; the true makespan is retained in `tv4.actual_makespan` and SOC
remains unchanged. Use the validator and oracle to check correctness and optimality.

If a solver writes paths separately, add `--paths file.txt --paths-format tv1`
or `--paths-format tv3` to the audit/export commands. See the upstream
[installation guide](https://github.com/MAPF-Competition/PlanViz#installation) and
[viewer manual](https://github.com/MAPF-Competition/PlanViz/blob/main/PlanViz.md).

## Team integration

Expected sibling checkouts:

```text
parent/
├── multi_agent_path/                 # this repository
├── mapf-cbs-core/                    # TV1
├── TV2_GTNC_TTrang/
│   └── TV2_ecbs_focal/                # TV2
└── BTL-GTNC-TTrang/
    └── TV3_conflict_benchmark/        # TV3
```

```bash
bash scripts/build.sh --integrations
./build-team/tv4_core_tests

./build-team/tv4_cbs \
  --instance ../BTL-GTNC-TTrang/TV3_conflict_benchmark/tests/data/tiny.inst \
  --solver cbs --conflict earliest --bypass on --timeout 10 \
  --output build-team/solution.json

python3 scripts/planviz.py --cli build-team/tv4_cli \
  --instance ../BTL-GTNC-TTrang/TV3_conflict_benchmark/tests/data/tiny.inst \
  --solution build-team/solution.json --output-dir build-team/planviz

.venv-planviz/bin/python third_party/PlanViz/script/run.py \
  --map build-team/planviz/map.map --plan build-team/planviz/plan.json
```

This example has SOC 13 and makespan 7. Available conflict policies are `first`,
`earliest`, and `cardinal`; Bypass is `on` or `off`.

TV4 uses namespace `mapf::tv4` and headers `tv4/*.hpp`. TV1 and TV3 have incompatible
`mapf` types. The legacy harness uses a separate executable; `group_solver` builds
a namespace-isolated copy of TV3 conflict/MDD code and links it with TV1 and TV2. Bypass is applied to a
build-directory copy of the **TV3 CBS harness**; teammate sources are unchanged.
`build-team/team/tv3_bypass/provenance.json` records upstream source hashes.

To use another parent directory:
`TV4_DEPS_ROOT=/path/to/parent bash scripts/build.sh --integrations`.
Custom checkout paths can be set through CMake's `TV4_CORE_DIR` and `TV4_TV3_DIR`.

## Audits, lower bounds, and statistics

```bash
./build/tv4_cli --mode lb --instance data/tiny.mapf
./build/tv4_cli --mode gap --soc 12 --bound 10 --bound-kind optimum
./build/tv4_cli --mode gap --soc 12 --bound 8 --bound-kind lb

python3 scripts/analysis.py data/resultsexample.csv \
  --a CBS --b ECBS --output build/statistics.json
```

The CSV example is synthetic. Real CSV inputs require
`instance_id,solver,status,validity,runtime,cost`, with one row per instance/solver.
Only validated solutions finishing before the timeout count as successful.
Statistics include median/IQR, paired McNemar, jointly-solved Wilcoxon, bootstrap
confidence intervals, and Holm correction for the two tests. Account for selection
bias, scenario dependence, and additional comparisons when interpreting results.

Reproduce the integration checks and summarize the legacy TV3 results:

```bash
python3 scripts/verify.py --cli build-team/tv4_cli \
  --cbs build-team/tv4_cbs --output-dir build-team/verification

python3 scripts/analyzetv3results.py \
  --results ../BTL-GTNC-TTrang/TV3_conflict_benchmark/results/ablation_test.jsonl \
  --output-dir build-team/tv3-summary
```

Legacy logs without paths remain explicitly **self-reported**, not independently
validated. Generated reports and development cases are recreated by these commands
instead of being stored in the source tree.

## Reproduce the course experiment and PDF report

The experiment follows Topic 9 in `Advanced_Algorithms_De_tai_BTL_VI.pdf`,
sections 3.2, 3.3, 4.3 and 6.1–6.2.

```bash
bash scripts/build.sh --integrations
./build-team/group_solver --map ../mapf-cbs-core/tests/data/tiny.map \
  --scen ../mapf-cbs-core/tests/data/tiny.scen --agents 3 \
  --solver ecbs --w 1.10 --timeout 60 --output build-team/ecbs.json

python3 scripts/download.py
python3 scripts/benchmark.py
# Optional paper-aligned exploratory probe: 45 agents, 3 scenarios, 60 seconds.
python3 scripts/runpaperprobe.py
```

If you skip the optional probe, omit `--paper-probe` when generating the report.

The fixed profile in `configs/course.json` uses 3 original MovingAI maps,
agent levels 2/4/8, all 25 original random scenario files per level, a 60-second
budget, one worker, four ECBS weights, and CBS policy/Bypass ablations: **1,800 runs**.
Every solution is externally rechecked and its paths are saved. Input, binary and
config hashes prevent incompatible checkpoint resumes. This suite uses low agent counts. TV3's harder six-level suite remains separate. Even scenarios are reserved for development; parameters are not selected
from current test outcomes. Memory/node cutoffs remain separate from timeout.

Generate the scientific plots, statistics, PDF report and readiness record:

```bash
sudo apt install texlive-latex-extra
python3 -m venv .venv-report
.venv-report/bin/python -m pip install -r requirements.txt
.venv-report/bin/python scripts/report.py --paper-probe build-team/paper-probe
python3 scripts/submission.py
python3 scripts/package.py --aa-root ..
```

Outputs are in `build-team/course-report/` and
`build-team/submission/AA-Topic9-technical.zip`. The report covers all six analysis
items, CT complexity, the single-w ECBS proof, priority/Bypass/symmetry discussion,
measured scaling/profiling, gaps, paired statistics and comparison with the papers
suggested by the teacher. It also explains how our setup differs from the papers in agent count,
memory, hardware, and search techniques.

A real **20-25 minute group video**, each member speaking **at least 4 minutes**
with their name visible, is still required. Team names, contribution percentages,
leader and deadline must be confirmed by the members. Start from
`configs/team.example.json` and fill in the agreed details.
Use `submission.py --contributions YOUR.json --video YOUR.mp4 --require-final`
to enforce the final delivery checks. The archive includes source, results, and the report. Record the video and
confirm the team details before submission; a recording outline is saved beside
the report. Do not commit raw results, build products or virtual environments.

## Bypass at higher agent counts

The density experiment uses the same three MovingAI maps at 16, 24, and 32
agents. Both CBS variants select the earliest conflict. Only Bypass changes
between them. ECBS at w=1.10 provides a separate reference. The full run uses
25 scenarios per map and level, a 60-second limit, and one worker (675 runs).

```bash
python3 scripts/benchmark.py --config configs/density.json --output-dir build-team/density
python3 scripts/density.py build-team/density
```

The runner resumes from saved results when the config, inputs, and binaries
match. For a quick check, use `configs/pilot.json` and `build-team/pilot`.
The pilot uses scenario 1 and a 3-second limit.

The summary counts pairs solved by both CBS variants and by either variant
alone. It reports runtime, expanded nodes, and process peak memory for the
jointly solved pairs. The peak memory field can include an inherited Linux
high-water mark. Use it as a diagnostic, not as a measurement of CT storage.
For ECBS, the summary separates exact gaps against solved CBS runs from upper
bounds based on a solver-certified lower bound.

## Model and limits

- Four-directional grid moves plus wait; vertex and edge-swap conflicts are forbidden.
- Coordinates are `(row, col)`, starting at zero. Agents stay at their final goal.
- SOC sums final arrival times; trailing goal waits do not add cost. Temporary goal
  visits followed by departure are allowed.
- Oracle defaults: 3 agents, 500,000 records, 10 seconds. Timeout/resource limits
  never certify infeasibility or optimal cost.
- `(SOC - LB) / LB` is an upper bound on relative gap unless the bound is an optimum.
  Ratios with a zero denominator are unavailable.
- The legacy TV1 standalone `mapf_solver` still has a high-level placeholder.
  Use `build-team/group_solver`: its CBS uses TV1 A* and TV3 conflict selection;
  its ECBS uses the supplied TV2 library. Both emit paths checked by TV4.

See [algorithm notes](docs/ALGORITHMS.md) for correctness and complexity.

## Layout

| Directory | Purpose |
|---|---|
| `include/tv4/`, `src/` | Validator, oracle, lower bounds, gap, Bypass hook, CLI |
| `integrations/`, `cmake/` | TV1/TV2/TV3 bridges, common group solver, Bypass integration |
| `scripts/` | Audits, PlanViz export, data conversion, batch runs and statistics |
| `tests/`, `data/` | Regression tests and small fixtures |

MovingAI conversion: `python3 scripts/movingai.py --help`.
Oracle checkpoint runner: `python3 scripts/batch.py --help`.
CLI options: `./build/tv4_cli --help`.

## CBS performance

TV4 counts collisions without materializing the full conflict list. After replanning
one agent, it recomputes only pairs involving that agent: O(k*T) time and O(1)
auxiliary count storage, instead of O(k^2*T) work and O(number of conflicts)
list storage. Conflict selection and tie-breaking stay the same. The change is local to TV4;
ECBS continues to use the TV2 library.
The differential test compares 5,000 full and incremental counts with TV3, including
unequal path lengths, empty paths, repeated vertices, swaps, and stay-at-target.

The exploratory before/after measurement uses the three slowest historical cases
per CBS variant, three repeats, alternating binary order. All 36 pairs preserved
paths, costs, search counts and Bypass decisions. Median paired search speedups
were 1.052–1.078x on these cases. Results may differ on other workloads.
Raw process peak-memory values did not establish a total RSS reduction and may
include inherited high-water marks. The allocation reduction concerns conflict
counting only; CT nodes and low-level search still dominate memory.

To measure a future revision, save the old binary before rebuilding, then run:

```bash
cp build-team/group_solver /tmp/group_solver_baseline
bash scripts/build.sh --integrations
python3 scripts/compare.py --baseline /tmp/group_solver_baseline
```

Measurements: `build-team/optimization/summary.json` and `runs.jsonl`.
The optimized full suite is saved separately in `build-team/course-results-optimized`;
its regenerated report is in `build-team/course-report-optimized`. Original course
results remain unchanged and retain their original binary fingerprint.

## File names

Use lowercase ASCII letters and digits in file names, with a dot before the
extension. Prefer one clear word, such as `benchmark.py` or `oracle.cpp`.
For tests, start the name with `test`, as in `testcli.py`. Keep standard tool
files such as `README.md`, `CMakeLists.txt`, and `.gitignore`. When renaming a
file, update its imports, build references, and documented commands.

## Attribution

TV4 code and documentation were developed with AI assistance. The CBS harness,
conflict detector, and MDD implementation used by the integration belong to TV3;
the low-level core belongs to TV1. PlanViz is a separate upstream project with its
own license and dependencies. TV2 supplies the ECBS library.
