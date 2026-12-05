#!/usr/bin/env python3
"""Generate audited tables, scientific figures, a PDF report and a submission readiness record."""
import argparse,collections,csv,hashlib,itertools,json,math,os,statistics,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from analysis import analyze,summary

def write_csv(path,rows):
    if not rows:return
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def tex(value):
    replacements={'\\':r'\textbackslash{}','&':r'\&','%':r'\%','$':r'\$','#':r'\#','_':r'\_','{':r'\{','}':r'\}','~':r'\textasciitilde{}','^':r'\textasciicircum{}'}
    return ''.join(replacements.get(c,c) for c in str(value))

def build(results,output,paper_probe=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    results,output=Path(results).resolve(),Path(output).resolve();output.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((results/'manifest.json').read_text());cfg=manifest['config']
    completion=json.loads((results/'completion.json').read_text())
    if not completion['complete']:raise ValueError('benchmark is incomplete')
    records=[json.loads(l) for l in (results/'runs.jsonl').read_text().splitlines() if l.strip()]
    expected=len(manifest['instances'])*len(cfg['solvers'])
    if len(records)!=expected or len({r['run_id'] for r in records})!=expected:raise ValueError('incomplete/duplicate run coverage')
    by_instance=collections.defaultdict(dict)
    for r in records:
        if r['fingerprint']!=manifest['fingerprint']:raise ValueError('run fingerprint mismatch')
        by_instance[r['instance_id']][r['solver']]=r
    errors=[];flat=[];gap_rows=[]
    for iid,variants in by_instance.items():
        optimal_costs={r['result']['cost'] for name,r in variants.items() if name.startswith('cbs-') and r['status']=='solved'}
        if len(optimal_costs)>1:errors.append({'instance':iid,'issue':'CBS optimal costs disagree'})
        optimum=next(iter(optimal_costs)) if len(optimal_costs)==1 else None
        for name,r in variants.items():
            result=r['result'];valid=r['status']=='solved' and r['external_validation'] and r['external_validation'].get('validity') is True
            if r['status'] in ['error','invalid'] or (r['status']=='solved' and not valid):errors.append({'run':r['run_id'],'issue':r['status']})
            cost=result.get('cost') if valid else None;lb=result.get('certified_lb');exact=optimum is not None and valid
            if exact and (cost<optimum or cost>r['w']*optimum+1e-9):errors.append({'run':r['run_id'],'issue':'optimality or w bound violated'})
            if optimum is not None and lb is not None and lb>optimum:errors.append({'run':r['run_id'],'issue':'certificate exceeds optimum'})
            denominator=optimum if exact else (result.get('lb_independent') if valid else None)
            gap=(cost-denominator)/denominator if valid and denominator and denominator>0 else None
            gap_rows.append({'instance_id':iid,'solver':name,'cost':cost,'optimum':optimum,'certified_lb_reported':lb,
                'gap':gap,'gap_kind':'exact' if exact else 'upper_bound' if valid else 'unavailable'})
            flat.append({'instance_id':iid,'solver':name,'status':r['status'],'validity':'true' if valid else '',
                'runtime':result.get('runtime',r['wall_time']),'cost':cost if valid else '',
                'map':r['map'],'k':r['k'],'scenario':r['scenario'],'w':r['w'],
                'hl_expanded':result.get('hl_expanded',0),'ll_calls':result.get('ll_calls',0),
                'peak_memory_kb':result.get('peak_memory_kb'),'makespan':result.get('makespan'),
                'runtime_lowlevel_s':result.get('runtime_lowlevel_s'),'runtime_detect_s':result.get('runtime_detect_s'),
                'bypass_accepted':result.get('bypass_accepted',0),'gap':gap,'gap_kind':gap_rows[-1]['gap_kind']})
    write_csv(output/'runs.csv',flat);write_csv(output/'gaps.csv',gap_rows)
    groups=collections.defaultdict(list)
    for r in flat:groups[(r['map'],r['k'],r['solver'])].append(r)
    tables=[]
    for (m,k,s),rows in sorted(groups.items()):
        ok=[r for r in rows if r['status']=='solved' and r['validity']=='true']
        stat=summary([r['runtime'] for r in ok])
        tables.append({'map':m,'k':k,'solver':s,'n':len(rows),'solved':len(ok),'success_rate':len(ok)/len(rows),
            'median_runtime':stat['median'],'iqr_runtime':stat['iqr'],
            'median_soc':statistics.median(r['cost'] for r in ok) if ok else None,
            'median_makespan':statistics.median(r['makespan'] for r in ok) if ok else None,
            'median_hl_expanded':statistics.median(r['hl_expanded'] for r in ok) if ok else None,
            'median_ll_calls':statistics.median(r['ll_calls'] for r in ok) if ok else None})
    write_csv(output/'by_map_level.csv',tables)
    comparisons=[];tests=[]
    for m in cfg['maps']:
        for k in cfg['levels']:
            subset=[r for r in flat if r['map']==m and r['k']==k]
            with tempfile.TemporaryDirectory() as d:
                file=Path(d)/'pairs.csv';write_csv(file,subset)
                for s in [v['name'] for v in cfg['solvers'] if v['name']!='cbs-earliest']:
                    report=analyze(file,'cbs-earliest',s,timeout=cfg['timeout'])
                    comparisons.append({'map':m,'k':k,'a':'cbs-earliest','b':s,'statistics':report})
                    tests.extend([report['mcnemar'],report['wilcoxon_runtime']])
    maximum=0
    for rank,test in enumerate(sorted(tests,key=lambda t:t['p_value'])):
        maximum=max(maximum,min(1.,(len(tests)-rank)*test['p_value']));test['p_holm_all_report_tests']=maximum
    (output/'paired_statistics.json').write_text(json.dumps(comparisons,indent=2)+'\n')
    plt.rcParams.update({'font.size':9,'figure.dpi':130,'savefig.bbox':'tight'})
    labels={v['name']:v['name'] for v in cfg['solvers']}
    slopes=[]
    fig,axes=plt.subplots(1,3,figsize=(12,3.2),sharey=False)
    for ax,m in zip(axes,cfg['maps']):
        for solver in ['cbs-earliest','cbs-first','cbs-cardinal','cbs-bypass','ecbs-1.20']:
            values=[next(t for t in tables if t['map']==m and t['k']==k and t['solver']==solver) for k in cfg['levels']]
            medians=[max(t['median_runtime'],1e-9) if t['median_runtime'] is not None else float('nan') for t in values]
            ax.loglog(cfg['levels'],medians,'o-',label=labels[solver])
            points=[(k,y) for k,y in zip(cfg['levels'],medians) if math.isfinite(y)]
            xs=[math.log(k) for k,y in points];ys=[math.log(y) for k,y in points]
            if len(points)<2:
                slopes.append({'map':m,'solver':solver,'descriptive_loglog_slope':None,'points':len(points)})
                continue
            mx,my=statistics.mean(xs),statistics.mean(ys)
            slope=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs)
            slopes.append({'map':m,'solver':solver,'descriptive_loglog_slope':slope,'points':len(xs)})
        ax.set_title(m);ax.set_xlabel('Agents k');ax.set_ylabel('Median solved runtime (s)');ax.grid(True,which='both',alpha=.2)
    axes[-1].legend(fontsize=6);fig.tight_layout();fig.savefig(output/'scaling.pdf');plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(12,3.2))
    for ax,m in zip(axes,cfg['maps']):
        for solver in ['cbs-earliest','ecbs-1.01','ecbs-1.20']:
            sr=[next(t['success_rate'] for t in tables if t['map']==m and t['k']==k and t['solver']==solver) for k in cfg['levels']]
            ax.plot(cfg['levels'],sr,'o-',label=solver)
        ax.set_title(m);ax.set_xlabel('Agents k');ax.set_ylabel('Success rate');ax.set_ylim(0,1.05);ax.grid(alpha=.2)
    axes[-1].legend(fontsize=7);fig.tight_layout();fig.savefig(output/'success.pdf');plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(12,3.2))
    for ax,m in zip(axes,cfg['maps']):
        vals=[next(t for t in tables if t['map']==m and t['k']==max(cfg['levels']) and t['solver']==f'ecbs-{w}') for w in ['1.01','1.05','1.10','1.20']]
        ax.plot([1.01,1.05,1.10,1.20],[t['median_runtime'] for t in vals],'o-');ax.set_title(m)
        ax.set_xlabel('Suboptimality factor w');ax.set_ylabel('Median solved runtime (s)');ax.grid(alpha=.2)
    fig.tight_layout();fig.savefig(output/'sensitivity.pdf');plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(12,3.2))
    for ax,m in zip(axes,cfg['maps']):
        rows=[r for r in flat if r['map']==m and r['k']==max(cfg['levels']) and r['solver']=='cbs-earliest' and r['validity']=='true']
        total=sum(r['runtime'] for r in rows);ll=sum(r['runtime_lowlevel_s'] or 0 for r in rows);det=sum(r['runtime_detect_s'] or 0 for r in rows)
        ax.bar(['Low-level','Conflict/MDD','Other'],[ll/total,det/total,max(0,total-ll-det)/total] if total>0 else [0,0,0]);ax.set_title(m);ax.set_ylabel('Fraction of CBS search time');ax.tick_params(axis='x',rotation=20)
    fig.tight_layout();fig.savefig(output/'profiling.pdf');plt.close(fig)
    all_ok=[r for r in flat if r['validity']=='true'];overall=[]
    for solver in labels:
        rows=[r for r in all_ok if r['solver']==solver]
        overall.append({'solver':solver,'solved':len(rows),'runs':sum(r['solver']==solver for r in flat),
            'median_runtime':statistics.median(r['runtime'] for r in rows) if rows else None,
            'iqr_runtime':summary([r['runtime'] for r in rows])['iqr'],
            'max_gap':max((r['gap'] for r in rows if r['gap'] is not None),default=None),
            'total_ct_expanded':sum(r['hl_expanded'] for r in rows),'total_ll_calls':sum(r['ll_calls'] for r in rows)})
    write_csv(output/'overall.csv',overall);write_csv(output/'descriptive_scaling.csv',slopes)
    metadata=json.loads((results/'metadata.json').read_text())
    environment=subprocess.run([sys.executable,'-m','pip','freeze'],capture_output=True,text=True)
    (output/'report_environment.txt').write_text('Python '+sys.version+'\n'+environment.stdout)
    readiness={'benchmark_complete':completion['complete'],'run_count':len(records),'independently_validated':len(all_ok),
        'maps':len(cfg['maps']),'levels':cfg['levels'],'scenarios_per_level':25,'timeout_seconds':cfg['timeout'],
        'errors':errors,'all_automated_checks_passed':not errors,
        'human_requirements_pending':['Record a real 20-25 minute group video; each member >=4 minutes, with names on screen.',
            'Confirm member identities, contribution percentages and leader; obtain all members agreement.',
            'Review the generated technical report and verify the LMS deadline from the actual exam date.'],
        'limitations':['Low-density public-test suite; not the harder six-level frozen TV3 experiment.',
            'Measured scaling covers only the tested sizes; worst-case complexity is analyzed separately.',
            'EECBS author code was not run; the paper comparison uses different experimental conditions.',
            'ECBS low-level wall-time breakdown is not instrumented; ECBS operation counts are reported.',
            'The independent oracle is for tiny instances; MovingAI exact gaps rely on validated optimal CBS.']}
    probe=None
    if paper_probe:
        probe=json.loads((Path(paper_probe)/'summary.json').read_text())
        if not probe.get('complete'):raise ValueError('paper probe is incomplete')
        readiness['paper_probe_runs']=probe['runs']
        with (Path(paper_probe)/'runs.jsonl').open() as source:
            for line in source:
                r=json.loads(line)
                if r['status'] in ['invalid','error']:errors.append({'probe_run':r['run_id'],'issue':r['status']})
        readiness['all_automated_checks_passed']=not errors
    (output/'readiness.json').write_text(json.dumps(readiness,indent=2)+'\n')
    def figure(name,caption):return '\\begin{figure}[ht]\\centering\\includegraphics[width=\\textwidth]{'+name+'}\\caption{'+caption+'}\\end{figure}\n'
    document=r'''\documentclass[11pt,a4paper]{article}
\usepackage[margin=2cm]{geometry}
\usepackage{amsmath,amssymb,booktabs,longtable,graphicx,hyperref}
\hypersetup{colorlinks=true,urlcolor=blue,linkcolor=blue}
\setlength{\emergencystretch}{3em}
\title{Topic 9: Multi-Agent Path Finding\\CBS, ECBS and Independent Verification}
\author{Four-member implementation: generated technical report\\Team review and contribution confirmation required}
\date{5 December 2026}
\begin{document}\maketitle
\begin{abstract}
We integrate an optimal Space-Time A* core, conflict selection and MDD classification,
a two-level focal ECBS implementation, and an independently written validator and
joint-state oracle. All experiment values below are generated from saved solver
outputs and external validation records. The scope is a fixed low-density MovingAI
course benchmark, not a claim of state-of-the-art scalability.
\end{abstract}
\section{Problem formulation and computational difficulty}
Input is a finite graph $G=(V,E)$, distinct starts $s_i$ and distinct targets $g_i$.
A path $\pi_i(t)$ either waits or traverses an edge each discrete timestep.
Vertex collisions and opposing edge swaps are forbidden; following and rotations
without these collisions are allowed. The agent remains at its target after its
final arrival $T_i$. We minimize $C=\sum_i T_i$; makespan is $\max_i T_i$.
An early target visit followed by departure does not end cost. These choices must
be specified to make benchmark comparisons meaningful [1]. Optimal MAPF is
NP-hard on general graphs [5]. This does not imply every individual grid is hard,
or that a three-point timing fit can recover the worst-case complexity.
\section{Algorithms and correctness}
\subsection{Space-Time A* and CBS}
The low-level state is $(v,t)$, with a BFS distance-to-go heuristic and vertex/edge
constraints checked at arrival time. A goal is terminal only when future target
constraints permit holding it. Late equivalent states are merged after the final
constraint time, giving terminating constrained low-level search.
CBS stores a constraint tree (CT). Each node has independent optimal paths and
cost equal to their sum. It pops minimum-cost nodes, finds a conflict, and creates
two children, forbidding the relevant event for one conflicting agent per child.
Every feasible resolution satisfies at least one child; low-level optimal paths
make each node cost a bound on all solutions below it. Thus the first conflict-free
node popped has minimum SOC [2]. With sufficient resources CBS finds a solution
whenever one exists: finitely many bounded-cost constraints and paths precede any
finite optimum. This implementation may report timeout/resource-limit on
infeasible instances rather than decide infeasibility; a resource cutoff is not a
completeness or optimality certificate.
\begin{verbatim}
OPEN <- root with one optimal path per agent
while OPEN is not empty:
  check time and node budgets
  N <- pop minimum (SOC, conflicts, id)
  if no conflict: return N.paths
  choose vertex/edge conflict
  generate each child by adding one constraint and replanning one agent
  optionally adopt a valid same-cost helpful bypass, keeping parent constraints
  otherwise insert both feasible children
\end{verbatim}
\subsection{ECBS and the single w bound}
The low level returns both a path cost $c_i$ and an admissible lower bound $\ell_i$;
these quantities are not interchangeable. Its focal invariant is
$c_i\leq w\ell_i$. For CT node $N$, $LB(N)=\sum_i\ell_i$ and
$C(N)\leq w LB(N)$. Let $L=\min_{N\in OPEN} LB(N)$; coverage of the solution
space gives $L\leq C^*$. High-level FOCAL admits only nodes with $C(N)\leq wL$.
A conflict-free focal node therefore satisfies $C\leq w C^*$, not $w^2 C^*$ [3,4].
The expanding parent stays covered until both children have been considered, so
an interrupted expansion does not discard its branch when reporting a bound.
\subsection{Design choices and improvements}
First chooses the earliest conflict of the first conflicting agent pair; Earliest
chooses the globally earliest conflict. Cardinal-first uses MDD singleton tests
at fixed optimal path costs to prioritize conflicts whose two branches both
increase cost. The classification is used on optimal CBS paths, not assumed valid
for arbitrary focal paths. Bypass adopts an alternate path of the same individual
cost only when it satisfies parent constraints and strictly reduces conflict
count; the child's extra constraint is not retained while discarding its sibling
[6]. Rectangle, corridor and target symmetry reasoning can remove equivalent
branches using stronger constraint structures; we analyze their purpose but do
not claim to implement them. WDG and EECBS explicit-estimation search are outside
this implementation's mandatory CBS+ECBS scope.
\section{Independent checking, oracle and gap}
The validator checks endpoints, terrain, move/wait legality, vertex/edge conflicts
and final-arrival cost without reusing solver conflict code. Short paths are padded
at targets. The joint-state oracle augments all positions with finished bits.
Committing at goal costs zero; every synchronized step costs the number of
unfinished agents. Committing each agent at its final arrival gives graph cost
exactly SOC, so nonnegative-weight Dijkstra gives optimal SOC. Unit-tick BFS would
optimize makespan instead. The default oracle limit is three agents and 500,000
records; it is used for development and regression, not large-map benchmarking.
Independent BFS gives $LB=\sum_i d(s_i,g_i)\leq C^*$. With optimum $C^*$,
relative gap is $(C-C^*)/C^*$; with only $LB>0$, $(C-LB)/LB$ is an upper bound on
the true relative gap. Zero-denominator ratios are unavailable.
\section{Time and space complexity}
Let $F$ be the number of reachable low-level states, bounded by a graph-size factor
times the relevant constraint-time range after merging late equivalent states.
Assuming constant-time constraint lookup, Space-Time A* takes $O(F\log F)$ time on bounded-degree grids and $O(F)$ storage,
plus heuristic construction $O(|V|+|E|)$. Hash-table lookup is expected constant time; adversarial hashing can add a constraint-count factor. CBS generates up to exponentially many CT
nodes in conflict-resolution depth $D$ (a binary-tree bound $O(2^D)$); each expansion
can replan two agents and inspect $O(k^2 H)$ path events. CT expansion counters count non-goal nodes that generate children for both solvers.
The implementation copies
path/constraint vectors per child, adding $O(L+d)$ memory per node at path volume
$L$ and constraint depth $d$. The node cap bounds stored nodes, not the underlying
worst-case complexity. ECBS adds OPEN/pending/FOCAL heaps and stale entries; focal
selection does not remove the exponential worst-case nature of MAPF.
MDD construction costs $O(H|V|)$ time/space per uncached agent; caches are invalidated
when relevant paths/constraints change. Validation costs $O(L+k^2H+k^2)$ time and
constant auxiliary space. Oracle state count is at most $|V|^k2^k$ with at most
$5^k+k$ successors; immutable records yield conservative $O(E'(k+\log E'))$ time and
$O(E'k)$ memory on its joint graph.
\section{Experimental protocol}
'''
    document+=f"We use {len(cfg['maps'])} original MovingAI maps, agent levels {tex(cfg['levels'])}, and all 25 original random scenario files per map/level, for {len(manifest['instances'])} instances and {len(records)} runs. The parameters were fixed before the current test run. Separate even scenarios and generated tiny regressions serve development; no parameters were tuned from this test's outcomes. The group had used this public benchmark family before; it is not a hidden test set.\n\n"
    document+=f"Compiler: {tex(metadata.get('compiler',{}).get('CMAKE_CXX_COMPILER_ID','unknown'))} {tex(metadata.get('compiler',{}).get('CMAKE_CXX_COMPILER_VERSION','unknown'))}, C++17, Release optimization. The budget is {cfg['timeout']} seconds, {cfg['memory_mb']} MiB address space and {cfg['max_nodes']} CT nodes per solver process, one worker, rotated solver order, seed {cfg['seed']}. Solvers are deterministic, so repeated seeds are not treated as independent trials. Machine: {tex(metadata['cpu_model'])}; {tex(metadata['ram'])}; {tex(metadata['platform'])}. Peak process memory, search runtime, operation counts, external validation time and wall time are saved. Hashes freeze binaries, input files and configuration.\n\n"
    document+=r'''Runtime summaries use median/IQR on valid successful runs. Paired tests are
stratified by map and agent count to avoid treating nested scenario prefixes as
independent samples. McNemar tests paired success, Wilcoxon tests jointly-solved
runtime differences, and Holm adjusts all p-values in this report family.
Wilcoxon assumes symmetric differences; the jointly-solved subset can be biased.
Bootstrap intervals use fixed-seed paired resampling. Results do not imply a
universal winner or monotonic runtime improvement with w.
\section{Measured results}
\begin{center}\small\resizebox{\textwidth}{!}{\begin{tabular}{lrrrrrr}\toprule
Solver & Solved/runs & Median seconds & IQR seconds & Max relative gap & CT expanded & LL calls\\\midrule
'''
    for row in overall:
        document+=f"{tex(row['solver'])} & {row['solved']}/{row['runs']} & {format(row['median_runtime'],'.6f') if row['median_runtime'] is not None else 'N/A'} & {format(row['iqr_runtime'],'.6f') if row['iqr_runtime'] is not None else 'N/A'} & {format(row['max_gap'],'.5f') if row['max_gap'] is not None else 'N/A'} & {row['total_ct_expanded']} & {row['total_ll_calls']} \\\\\n"
    document+=r'\bottomrule\end{tabular}}\end{center}'+'\n'
    document+=f"There were {len(errors)} audited inconsistencies and {len(all_ok)} externally validated solutions. Full map/level median and IQR values are in by\\_map\\_level.csv; per-instance exact gaps are in gaps.csv; effect summaries, bootstrap intervals and adjusted p-values are in paired\\_statistics.json.\n"
    document+=r'\begin{center}\small\resizebox{\textwidth}{!}{\begin{tabular}{lrrrrr}\toprule Map & k & Median SOC & Median makespan & Median seconds & IQR seconds\\\midrule'+'\n'
    for t in [t for t in tables if t['solver']=='cbs-earliest']:
        short=t['map'].split('-')[0]
        document+=f"{tex(short)} & {t['k']} & {t['median_soc']} & {t['median_makespan']} & {t['median_runtime']:.6f} & {t['iqr_runtime']:.6f} \\\\\n"
    document+=r'\bottomrule\end{tabular}}\end{center}'+'\n'
    document+=figure('scaling.pdf','Log-log median runtime versus agent count. These three-point slopes are descriptive and do not estimate asymptotic worst-case complexity.')
    document+=figure('success.pdf','Success rate under the declared 60-second budget. High success at low agent density does not establish hard-instance scalability.')
    document+=figure('sensitivity.pdf','ECBS sensitivity at the largest tested agent count. No monotonic runtime assumption is imposed.')
    document+=figure('profiling.pdf','Instrumented CBS search-time breakdown. ECBS low-level timing is unavailable; its operation counts remain reported.')
    document+=r'''\section{Comparison with the suggested papers}
Stern et al. [1] motivates explicit conflict, objective and target-behavior choices
and the original MovingAI scenario structure. Our protocol preserves those input
files and records hashes. CBS follows the two-level optimal-search structure [2].
The ECBS implementation uses the lower-bound-based high-level admission rule [3],
while EECBS [4] replaces high-level selection with explicit-estimation search and
adds further improvements. We do not rename ECBS as EECBS.
The EECBS paper's Section 3 uses random-32-32-20 with 45--150 agents, 25 random
instances per count, one minute per instance and w from 1.02 to 1.20. Its wider
Section 5 experiment uses six maps, an Intel Xeon 8260 and 16 GB memory. Our much
lower densities, hardware and memory budget differ. Therefore our success curves
cannot reproduce the paper's hard-instance ranking or support a numerical speedup
claim over EECBS. The comparison identifies these methodological differences
rather than copying published numbers into our measured results.
__PROBE_SECTION__
\section{Conclusion and limitations}
The group code now has a common CBS/ECBS entry point and a reproducible independent
audit path. The measured low-density suite satisfies the declared map/scenario/time
coverage and supports correctness, parameter-sensitivity and ablation checks.
Harder agent levels, a matched authors-code EECBS reference, more profiling of ECBS,
and empirical symmetry/WDG improvements remain extensions. The harder frozen TV3
manifest has not been relabeled as completed by this smaller experiment.
\appendix\section{Contribution, AI use and remaining delivery actions}
TV1 contributes the model, MovingAI loader and optimal Space-Time A*. TV2 contributes
ECBS/FOCAL. TV3 contributes conflict selection, MDDs and benchmark infrastructure.
TV4 contributes independent oracle/validation, bounds/statistics, integration and
Bypass glue. Integration code and report generation use AI assistance. Each member
must personally understand and explain the code and proof they submit.
Member names, the final contribution percentages and leader must be confirmed by
the team; this generated report does not fabricate approval. A real 20--25 minute
video with each member speaking at least four minutes and their name visible is
still required. No synthetic recording is presented as a member's contribution.
The exam date and LMS submission deadline must be checked by the leader.
\section{References}
\begin{enumerate}
\item Stern et al. Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks.
SoCS 2019. \url{https://arxiv.org/abs/1906.08291}.
\item Sharon, Stern, Felner and Sturtevant. Conflict-based search for optimal
multi-agent pathfinding. Artificial Intelligence 219, 2015, 40--66.
\url{https://doi.org/10.1016/j.artint.2014.11.006}.
\item Barer, Sharon, Stern and Felner. Suboptimal Variants of the Conflict-Based
Search Algorithm for the Multi-Agent Pathfinding Problem. ECAI 2014.
\item Li, Ruml and Koenig. EECBS: A Bounded-Suboptimal Search for Multi-Agent Path
Finding. AAAI 2021. \url{https://arxiv.org/abs/2010.01367}.
\item Yu and LaValle. Structure and Intractability of Optimal Multi-Robot Path
Planning on Graphs. AAAI 2013. \url{https://doi.org/10.1609/aaai.v27i1.8541}.
\item Boyarski et al. ICBS: Improved Conflict-Based Search Algorithm for Multi-Agent
Pathfinding. IJCAI 2015. \url{https://ijcai.org/proceedings/2015/0110.pdf}.
\end{enumerate}
\end{document}
'''
    probe_text=''
    if probe:
        probe_text=r'\subsection{Exploratory paper-aligned probe}'+'\n'
        probe_text+='A separate fixed probe uses random-32-32-20, 45 agents, original random scenarios 1--3, w=1.02/1.10/1.20, and a 60-second limit, matching selected Section 3 parameters of the EECBS paper. It still differs in sample count (3 instead of 25), memory (768 MiB instead of 16 GB), node cap and hardware. The EECBS author implementation was not run. Resource-limit outcomes are reported separately from timeouts.\n'
        probe_text+=r'\begin{center}\begin{tabular}{lrrr}\toprule Solver & Solved & Resource limit & Timeout\\\midrule'+'\n'
        for solver,counts in probe['counts'].items():
            probe_text+=tex(solver)+' & '+str(counts.get('solved',0))+' & '+str(counts.get('resource_limit',0))+' & '+str(counts.get('timeout',0))+r' \\'+'\n'
        probe_text+=r'\bottomrule\end{tabular}\end{center}'+'\n'
        probe_text+='This small probe demonstrates why low-density success cannot be extrapolated to paper-scale cases; it is exploratory evidence, not a statistical ranking against EECBS.\n'
    document=document.replace('__PROBE_SECTION__',probe_text)
    (output/'report.tex').write_text(document)
    for _ in range(2):
        proc=subprocess.run(['pdflatex','-interaction=nonstopmode','-halt-on-error','report.tex'],cwd=output,capture_output=True,text=True)
        if proc.returncode:raise ValueError('PDF build failed: '+proc.stdout[-3000:])
    (output/'video_outline.txt').write_text('GROUP VIDEO: 22 minutes total; real member recordings required.\n\n'
        '00:00-05:30 Member 1: model, Space-Time A*, constraints, CBS proof and complexity.\n'
        '05:30-11:00 Member 2: ECBS low/high FOCAL, separate cost/LB, w proof, sensitivity.\n'
        '11:00-16:30 Member 3: NP-hardness, conflict policies, exact MDD cardinality, benchmark design.\n'
        '16:30-22:00 Member 4: independent validator, finished-bit Dijkstra oracle, gap, paired statistics, Bypass and limitations.\n\n'
        'Show the actual speaker name. Explain pseudocode and invariants rather than reading code.\n'
        'Use a validated PlanViz export and the generated scaling/sensitivity/ablation tables.\n'
        'Explain the differences from EECBS experiments and identify legacy results without saved paths.\n')
    print(json.dumps({'report':str(output/'report.pdf'),'automated_checks_passed':not errors,'runs':len(records),'validated':len(all_ok),'human_delivery_actions':readiness['human_requirements_pending']},indent=2))
    return readiness
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--results',default='build-team/course-results');p.add_argument('--output-dir',default='build-team/course-report');p.add_argument('--paper-probe');a=p.parse_args()
    try:r=build(a.results,a.output_dir,a.paper_probe);raise SystemExit(0 if r['all_automated_checks_passed'] else 1)
    except (ValueError,OSError,KeyError) as e:p.exit(2,str(e)+'\n')
