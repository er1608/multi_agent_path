# MAPF — Member 4

C++17 and Python tools for independent MAPF validation, a small optimal joint-state
oracle, lower bounds, solution audits, statistics, and CBS Bypass integration.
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
python3 scripts/audit_solution.py --cli build/tv4_cli \
  --instance data/tiny.mapf --solution build/solution.json --oracle --w 1
```

The build script compiles the project and runs CTest. The example has optimal
SOC 4 and makespan 2. `data/leave_goal.mapf` requires an agent to leave its goal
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
python3 scripts/export_planviz.py --cli build/tv4_cli \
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
remains unchanged. Playback is a visualization, not an optimality certificate.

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
└── BTL-GTNC-TTrang/
    └── TV3_conflict_benchmark/       # TV3
```

```bash
bash scripts/build.sh --integrations
./build-team/tv4_core_tests

./build-team/tv4_cbs \
  --instance ../BTL-GTNC-TTrang/TV3_conflict_benchmark/tests/data/tiny.inst \
  --solver cbs --conflict earliest --bypass on --timeout 10 \
  --output build-team/solution.json

python3 scripts/export_planviz.py --cli build-team/tv4_cli \
  --instance ../BTL-GTNC-TTrang/TV3_conflict_benchmark/tests/data/tiny.inst \
  --solution build-team/solution.json --output-dir build-team/planviz

.venv-planviz/bin/python third_party/PlanViz/script/run.py \
  --map build-team/planviz/map.map --plan build-team/planviz/plan.json
```

This example has SOC 13 and makespan 7. Available conflict policies are `first`,
`earliest`, and `cardinal`; Bypass is `on` or `off`.

TV4 uses namespace `mapf::tv4` and headers `tv4/*.hpp`. TV1 and TV3 have incompatible
`mapf` types, so each is linked in a separate executable. Bypass is applied to a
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

python3 scripts/analyze_results.py data/results_example.csv \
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
python3 scripts/run_team_verification.py --cli build-team/tv4_cli \
  --cbs build-team/tv4_cbs --output-dir build-team/verification

python3 scripts/analyze_tv3_results.py \
  --results ../BTL-GTNC-TTrang/TV3_conflict_benchmark/results/ablation_test.jsonl \
  --output-dir build-team/tv3-summary
```

Legacy logs without paths remain explicitly **self-reported**, not independently
validated. Generated reports and development cases are recreated by these commands
instead of being stored in the source tree.

## Model and limits

- Four-directional grid moves plus wait; vertex and edge-swap conflicts are forbidden.
- Coordinates are `(row, col)`, starting at zero. Agents stay at their final goal.
- SOC sums final arrival times; trailing goal waits do not add cost. Temporary goal
  visits followed by departure are allowed.
- Oracle defaults: 3 agents, 500,000 records, 10 seconds. Timeout/resource limits
  never certify infeasibility or optimal cost.
- `(SOC - LB) / LB` is an upper bound on relative gap unless the bound is an optimum.
  Ratios with a zero denominator are unavailable.
- The provided TV1 checkout has low-level A* but no high-level CBS/ECBS. The TV2
  ECBS source is not included. This project does not certify an unavailable solver.

See [algorithm notes](docs/ALGORITHMS.md) for correctness and complexity.

## Layout

| Directory | Purpose |
|---|---|
| `include/tv4/`, `src/` | Validator, oracle, lower bounds, gap, Bypass hook, CLI |
| `integrations/`, `cmake/` | TV1 bridge and TV3 harness integration |
| `scripts/` | Audits, PlanViz export, data conversion, batch runs and statistics |
| `tests/`, `data/` | Regression tests and small fixtures |

MovingAI conversion: `python3 scripts/convert_movingai.py --help`.
Oracle checkpoint runner: `python3 scripts/run_batch.py --help`.
CLI options: `./build/tv4_cli --help`.

## Attribution

TV4 code and documentation were developed with AI assistance. The CBS harness,
conflict detector, and MDD implementation used by the integration belong to TV3;
the low-level core belongs to TV1. PlanViz is a separate upstream project with its
own license and dependencies. Preserve these attributions in the group submission.
