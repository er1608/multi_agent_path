#include "solver.hpp"
#include "conflictcount.hpp"
#include "bridge.hpp"
#include "tv4/bypass.hpp"
#include "lowlevel/space_time_astar.h"
#include "tv3/mdd.hpp"
#include <algorithm>
#include <chrono>
#include <functional>
#include <memory>
#include <queue>
#include <stdexcept>
#include <tuple>
namespace mapf::tv4::group {
namespace {
using Clock=std::chrono::steady_clock;
struct Node {
    std::vector<mapf::Path> paths;
    std::vector<mapf::Constraint> constraints;
    std::vector<std::shared_ptr<const tv3::Mdd>> mdds;
    int cost=0;std::size_t conflicts=0,id=0;
};
struct Compare {bool operator()(const std::shared_ptr<Node>& a,const std::shared_ptr<Node>& b)const {
    return std::tie(a->cost,a->conflicts,a->id)>std::tie(b->cost,b->conflicts,b->id);
}};
}
Result solve_cbs(const mapf::Instance& in,const Options& options) {
    Result output;auto& result=output.solve;
    const auto start=Clock::now();const auto deadline=start+std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(options.timeout));
    auto finish=[&](mapf::SolveStatus status,const std::string& message="") {
        result.status=status;result.error=message;
        result.runtime_s=std::chrono::duration<double>(Clock::now()-start).count();return output;
    };
    auto policy=tv3::parse_policy(options.policy);
    if(!policy) throw std::invalid_argument("unknown conflict policy");
    const bool cardinal=*policy==tv3::ConflictPolicy::CardinalFirst;
    std::vector<mapf::HeuristicTable> heuristics;
    int independent=0;
    for(const auto& a:in.agents) {
        heuristics.emplace_back(in.grid,a.goal);
        if(!heuristics.back().reachable(a.start)) return finish(mapf::SolveStatus::NoSolution,"unreachable individual goal");
        independent+=heuristics.back().distance(a.start);
    }
    result.lb_independent=independent;result.lb_certified=independent;result.lb_source="independent";
    auto lowlevel=[&](int agent,const std::vector<mapf::Constraint>& constraints) {
        mapf::ConstraintTable table(agent,in.agents[agent].goal);
        for(const auto& c:constraints)table.add(c);
        auto found=mapf::find_path(in.grid,heuristics[agent],in.agents[agent].start,table,deadline);
        ++result.ll_calls;result.ll_expanded+=found.expanded;result.ll_generated+=found.generated;
        result.runtime_lowlevel_s+=found.runtime_s;return found;
    };
    auto root=std::make_shared<Node>();root->mdds.resize(in.agents.size());
    for(std::size_t i=0;i<in.agents.size();++i) {
        auto found=lowlevel(static_cast<int>(i),{});
        if(found.status==mapf::SearchStatus::Timeout)return finish(mapf::SolveStatus::Timeout);
        if(found.status!=mapf::SearchStatus::Solved)return finish(mapf::SolveStatus::NoSolution);
        root->cost+=found.cost;root->paths.push_back(std::move(found.path));
    }
    auto conflict_count=[&](const std::vector<mapf::Path>& paths) {
        auto began=Clock::now();auto count=count_conflicts(paths);
        result.runtime_detect_s+=std::chrono::duration<double>(Clock::now()-began).count();return count;
    };
    root->conflicts=conflict_count(root->paths);
    tv3::Grid tv3_grid;tv3_grid.height=in.grid.height();tv3_grid.width=in.grid.width();
    for(int v=0;v<in.grid.size();++v)tv3_grid.passable.push_back(in.grid.passable(v));
    std::priority_queue<std::shared_ptr<Node>,std::vector<std::shared_ptr<Node>>,Compare> open;
    open.push(root);result.hl_generated=1;std::size_t next_id=1;
    const auto converted=core_bridge::convert(in);
    while(!open.empty()) {
        result.lb_frontier=open.top()->cost;result.lb_certified=std::max(independent,*result.lb_frontier);
        result.lb_source="frontier";result.frontier_consistent=true;
        if(Clock::now()>=deadline)return finish(mapf::SolveStatus::Timeout);
        if(options.max_nodes && result.hl_generated>=options.max_nodes)
            return finish(mapf::SolveStatus::Error,"resource_limit: CT node cap");
        auto node=open.top();open.pop();
        // While expanding, the popped node still covers its unfinished branches.
        auto began=Clock::now();
        auto get_mdd=[&](int agent)->const tv3::Mdd& {
            auto& cached=node->mdds[agent];
            if(!cached) {
                mapf::ConstraintTable table(agent,in.agents[agent].goal);
                for(const auto& c:node->constraints)table.add(c);
                tv3::MddConstraints c;
                c.vertex_blocked=[&](int v,int t){return table.is_vertex_blocked(v,t);};
                c.edge_blocked=[&](int u,int v,int t){return table.is_edge_blocked(u,v,t);};
                c.goal_last_blocked=table.goal_hold_time()-1;
                cached=std::make_shared<const tv3::Mdd>(tv3::build_mdd(tv3_grid,in.agents[agent].start,
                    in.agents[agent].goal,static_cast<int>(node->paths[agent].size())-1,c));
            }
            return *cached;
        };
        auto classify=[&](const tv3::Conflict& c){return tv3::classify_with_mdds(c,get_mdd(c.a1),get_mdd(c.a2));};
        auto conflict=tv3::select_conflict(node->paths,*policy,cardinal?tv3::CardinalityFn(classify):tv3::CardinalityFn{});
        result.runtime_detect_s+=std::chrono::duration<double>(Clock::now()-began).count();
        if(!conflict) {
            result.paths=node->paths;result.soc=node->cost;int makespan=0;
            for(const auto& p:result.paths)makespan=std::max(makespan,static_cast<int>(p.size())-1);
            result.makespan=makespan;result.lb_certified=node->cost;result.lb_source="optimal";
            return finish(mapf::SolveStatus::Solved);
        }
        ++result.hl_expanded; // Count non-goal CT nodes expanded, matching TV2.
        std::vector<std::shared_ptr<Node>> pending;bool adopted=false;
        for(int side=0;side<2;++side) {
            const auto& c=*conflict;int agent=side?c.a2:c.a1;
            const bool edge=c.type==tv3::ConflictType::Edge;
            mapf::Constraint constraint{agent,edge?mapf::ConstraintType::Edge:mapf::ConstraintType::Vertex,
                edge?(side?c.v2:c.v1):-1,edge?(side?c.v1:c.v2):c.v1,c.t};
            auto child=std::make_shared<Node>(*node);child->constraints.push_back(constraint);
            auto found=lowlevel(agent,child->constraints);
            if(found.status==mapf::SearchStatus::Timeout)return finish(mapf::SolveStatus::Timeout);
            if(found.status!=mapf::SearchStatus::Solved)continue;
            child->cost=node->cost-static_cast<int>(node->paths[agent].size())+1+found.cost;
            auto count_start=Clock::now();
            child->conflicts=updated_conflicts(node->conflicts,node->paths,agent,found.path);
            result.runtime_detect_s+=std::chrono::duration<double>(Clock::now()-count_start).count();
            child->paths[agent]=std::move(found.path);child->mdds[agent].reset();
            child->id=next_id++;
            if(options.bypass && child->cost==node->cost && child->conflicts<node->conflicts) {
                auto bp_start=Clock::now();++output.bypass_attempts;
                auto converted_paths=core_bridge::convert(in.grid,child->paths);
                auto respects=[&](const Paths&) {
                    for(const auto& c:node->constraints) {
                        const auto& p=child->paths[c.agent];
                        auto at=[&](int t){return p[std::min(static_cast<std::size_t>(t),p.size()-1)];};
                        if(at(c.timestep)==c.to && (c.type==mapf::ConstraintType::Vertex || at(c.timestep-1)==c.from))return false;
                    }
                    return true;
                };
                auto decision=evaluate_bypass(converted,core_bridge::convert(in.grid,node->paths),converted_paths,respects);
                output.bypass_seconds+=std::chrono::duration<double>(Clock::now()-bp_start).count();
                if(decision.accepted) {
                    child->constraints=node->constraints;child->mdds.assign(in.agents.size(),nullptr);
                    open.push(child);++result.hl_generated;++output.bypass_accepted;adopted=true;break;
                }
            }
            pending.push_back(child);
        }
        if(!adopted)for(auto& child:pending){open.push(std::move(child));++result.hl_generated;}
    }
    return finish(mapf::SolveStatus::NoSolution,"CT frontier exhausted");
}
}
