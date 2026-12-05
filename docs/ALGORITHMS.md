# Algorithm notes

## Model and validation

Agents move on a finite four-connected grid or wait. Time is discrete. Vertex
collisions and edge swaps are forbidden; following and collision-free rotations
are allowed. Paths are padded at their goals after completion.

Let t_i be the earliest time after which agent i remains at its goal forever.
SOC is the sum of t_i, and makespan is their maximum. An agent may visit its goal,
leave, and return. Only the final arrival ends its cost; trailing goal waits are
removed when computing metrics.

The independent validator checks instance structure, starts/goals, obstacles,
individual moves, then all agent pairs through the longest input path. Beyond that
horizon all agents occupy distinct goals, so no new conflicts arise. The optional
constraint checker uses arrival-time semantics and checks future goal constraints
against the padded paths.

For k agents, total input path length L and horizon H, validation takes
O(L + H*k^2 + k^2) time and O(1) auxiliary space, excluding input and result.
Checking C additional constraints costs O(C).

## Optimal joint-state oracle

Each state contains all agent positions and a finished bit per agent. An unfinished
agent at its goal can commit to staying there forever through a zero-cost edge.
Each synchronous move/wait step costs the number of unfinished agents.

Every valid MAPF solution can commit each agent at its final arrival, giving graph
path cost equal to SOC. Every all-finished graph path describes a collision-free
solution. Delaying commitment after the last arrival cannot improve its cost.
Therefore the minimum graph cost equals optimal SOC. Dijkstra is correct because
all edge weights are nonnegative, including the zero-cost commitments.

Unit-cost BFS over joint positions would minimize makespan and is insufficient for
SOC. The implementation uses no arbitrary time horizon. It reports infeasible only
after exhausting the finite state graph; timeout and record limits remain unknown.

With v free cells and k agents, S <= v^k * 2^k states and at most 5^k+k outgoing
edges per state. Let E be the number of graph edges. Vector hashing costs O(k),
and immutable records retain parent links during improvements. A conservative bound
is O(E*(k+log E)) time and O(E*k) space; the best-state table uses O(S*k).
The record limit includes improvements, not just distinct states.

## Bounds and gap

Independent BFS ignores other agents and computes d_i for each start/goal pair.
Every valid path costs at least d_i, so sum(d_i) is a global lower bound. An
individually unreachable goal proves infeasibility; individual reachability does
not prove a joint solution exists. Cost is O(k*(V+E_grid)) time and O(V+k) space.

For validated solution cost C and known optimum C*, exact relative gap is
(C-C*)/C*. With only LB>0, (C-LB)/LB is an upper bound on that gap. Zero denominators
produce no ratio. C <= w*LB is sufficient to certify C <= w*C*, but failing that
check cannot establish a violation without an optimum. Frontier certificates are
not inferred from unaudited historical logs.

## CBS Bypass

A candidate is eligible when individual paths are valid, every agent retains its
cost, all parent constraints hold, and the total conflict count strictly decreases.
The TV3 integration clones the parent node, preserves its constraint chain, adopts
the candidate paths, resets MDD caches, updates metadata and requeues the node.
It discards pending children only after this replacement. Adopting the child's new
constraint while discarding its sibling could lose completeness.

The hook assumes optimal low-level paths and sound CBS node bounds. It is not an
ECBS bound proof. Its cost is O(L+H*k^2), plus the parent-constraint predicate.
The integration uses a generated copy of TV3's harness and records source hashes;
it fails if expected patch anchors change.

## Statistics

McNemar compares paired success outcomes. Wilcoxon compares runtime differences
on jointly-solved validated instances, removes zero differences and averages tied
ranks. Exact sign-flip probabilities are used for at most 100 nonzero differences;
larger samples use a tie-adjusted normal approximation. Median-difference bootstrap
intervals use 2,000 resamples and a fixed seed. Holm adjusts the two tests within
each report, not every map, configuration or pair across an entire experiment.

Report success alongside conditional runtime results. Jointly-solved selection can
bias comparisons; Wilcoxon assumes symmetric differences. Repeated seeds and nested
agent-count prefixes may not be independent. Legacy logs without paths retain a
self-reported evidence label.

## Group solver and references

`integrations/group/cbs.cpp` provides high-level CBS using TV1 Space-Time A*.
TV3's conflict/MDD source is namespace-isolated into a build-only copy, preserving
source hashes. `integrations/group/ecbs.cpp` adapts the TV2 ECBS library to the same
interface. The common executable supports MovingAI `--map --scen --agents` and
normalized row/column output. Both solvers count non-goal CT nodes expanded;
`hl_selected` adds the selected solution node when solved. Unmeasured ECBS timing fields are reported as null.

TV2's native JSON uses x/y pairs. The audit adapter recognizes its explicit engine
identifier and converts those pairs before independent validation. The group
interface always declares `paths_format=row_col` and avoids this ambiguity.

The generated PDF follows the teacher's six required analysis items, including a
qualitative comparison with the EECBS paper. ECBS uses low-level admissible bounds
and high-level cost admission against the minimum global lower bound, so the
factor is w rather than w squared. EECBS adds explicit-estimation selection and learned estimates; neither is
implemented here. Symmetry reasoning and WDG are possible extensions.

Primary references: [Stern et al., SoCS 2019](https://arxiv.org/abs/1906.08291),
[Sharon et al., AIJ 2015](https://doi.org/10.1016/j.artint.2014.11.006),
[Li, Ruml and Koenig, AAAI 2021](https://arxiv.org/abs/2010.01367),
[Boyarski et al., IJCAI 2015](https://ijcai.org/proceedings/2015/0110.pdf), and
[Yu and LaValle, AAAI 2013](https://doi.org/10.1609/aaai.v27i1.8541).
