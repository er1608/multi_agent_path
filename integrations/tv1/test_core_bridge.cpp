#include "bridge.hpp"
#include "lowlevel/space_time_astar.h"
#include "tv4/analysis.hpp"
#include "tv4/joint_state_oracle.hpp"
#include <chrono>
#include <cstdlib>
#include <iostream>
namespace t4=mapf::tv4;
void require(bool c,const char* message) {
    if(!c) {std::cerr<<message<<'\n'; std::exit(1);}
}
int main() {
    const auto grid=mapf::grid_from_rows({"...",".@.","..."});
    int comparisons=0;
    for(int s=0;s<grid.size();++s) for(int g=0;g<grid.size();++g) {
        if(!grid.passable(s) || !grid.passable(g)) continue;
        mapf::Instance one{grid,{{s,g}}};
        mapf::HeuristicTable h(grid,g);
        mapf::ConstraintTable table(0,g);
        const auto found=mapf::find_path(grid,h,s,table,std::chrono::steady_clock::now()+std::chrono::seconds(2));
        const auto reference=t4::solve_joint_state(t4::core_bridge::convert(one));
        require(found.status==mapf::SearchStatus::Solved,"TV1 search failed");
        require(reference.status==t4::OracleStatus::solved && reference.optimal_soc==found.cost,"oracle cost mismatch");
        require(found.lower_bound==found.cost,"TV1 cost/LB contract mismatch");
        require(t4::core_bridge::validate(one,{found.path}).valid,"TV4 rejected TV1 path");
        require(t4::independent_lower_bound(t4::core_bridge::convert(one)).soc==found.cost,"LB mismatch");
        ++comparisons;
    }
    const auto line=mapf::grid_from_rows({"..."});
    mapf::Instance one{line,{{0,0}}};
    mapf::HeuristicTable h(line,0);
    mapf::ConstraintTable table(0,0);
    std::vector<mapf::Constraint> constraints{{0,mapf::ConstraintType::Vertex,-1,0,2}};
    table.add(constraints[0]);
    const auto found=mapf::find_path(line,h,0,table,std::chrono::steady_clock::now()+std::chrono::seconds(2));
    require(found.status==mapf::SearchStatus::Solved && found.cost==3,"future goal constraint/final arrival");
    require(t4::core_bridge::validate(one,{found.path},constraints).valid,"future constraint conversion");
    require(!t4::core_bridge::validate(one,{{0}},constraints).valid,"held goal violation missed");
    require(!t4::core_bridge::validate(one,{{999}}).valid,"out of range core cell accepted");
    mapf::Instance two{line,{{0,1},{2,0}}};
    require(!t4::core_bridge::validate(two,{{0,1},{2,1,0}}).valid,"vertex conflict missed");
    std::cout<<comparisons<<" TV1 low-level cases agree with independent TV4 oracle; constraints pass\n";
}
