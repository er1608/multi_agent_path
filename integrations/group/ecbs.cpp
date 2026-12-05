#include "solver.hpp"
#include "tv2/ecbs.hpp"
namespace mapf::tv4::group {
Result solve_ecbs(const mapf::Instance& in,const Options& options) {
    tv2::Instance source;source.grid.width=in.grid.width();source.grid.height=in.grid.height();
    source.grid.rows.assign(source.grid.height,std::string(source.grid.width,'@'));
    for(int v=0;v<in.grid.size();++v)if(in.grid.passable(v))source.grid.rows[in.grid.row(v)][in.grid.col(v)]='.';
    for(const auto& a:in.agents)source.agents.push_back({a.start,a.goal});
    tv2::Config config;config.w=options.w;config.timeout=options.timeout;
    config.conflict_policy=options.policy;config.max_high_level_nodes=options.max_nodes;
    const auto found=tv2::solve(source,config);Result out;auto& r=out.solve;
    switch(found.status) {
        case tv2::Status::solved:r.status=mapf::SolveStatus::Solved;break;
        case tv2::Status::timeout:r.status=mapf::SolveStatus::Timeout;break;
        case tv2::Status::no_solution:r.status=mapf::SolveStatus::NoSolution;break;
        default:r.status=mapf::SolveStatus::Error;
    }
    r.error=found.status==tv2::Status::resource_limit?"resource_limit: CT node cap":found.message;
    r.paths=found.paths;if(found.cost>=0)r.soc=found.cost;if(found.makespan>=0)r.makespan=found.makespan;
    r.lb_independent=found.lb_independent;r.lb_frontier=found.lb_frontier;r.lb_certified=found.certified_lb;
    r.frontier_consistent=found.frontier_consistent;r.lb_source="max(independent,frontier)";
    r.hl_expanded=found.hl_expanded;r.hl_generated=found.hl_generated;r.ll_calls=found.ll_calls;
    r.ll_expanded=found.ll_expanded;r.ll_generated=found.ll_generated;r.runtime_s=found.runtime;return out;
}
}
