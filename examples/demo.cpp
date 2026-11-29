#include "tv4/analysis.hpp"
#include "tv4/bypass.hpp"
#include "tv4/joint_state_oracle.hpp"
#include "tv4/validator.hpp"
#include <iostream>
int main() {
    const mapf::tv4::Instance instance{{"...", "..."}, {{0,0}, {1,2}}, {{0,2}, {1,0}}};
    const mapf::tv4::Paths paths{{{0,0}, {0,1}, {0,2}}, {{1,2}, {1,1}, {1,0}}};
    const auto check = mapf::tv4::validate(instance, paths);
    std::cout << "valid=" << check.valid << " SOC=" << check.soc
              << " makespan=" << check.makespan << '\n';
    const auto oracle = mapf::tv4::solve_joint_state(instance);
    std::cout << "oracle=" << mapf::tv4::status_name(oracle.status)
              << " optimal_SOC=" << oracle.optimal_soc << '\n';
    const auto bound=mapf::tv4::independent_lower_bound(instance);
    std::cout << "independent_LB=" << bound.soc << '\n';
    const mapf::tv4::Instance b{{"...","..."},{{0,0},{0,2}},{{1,2},{1,0}}};
    const mapf::tv4::Paths parent{{{0,0},{0,1},{0,2},{1,2}},{{0,2},{0,1},{0,0},{1,0}}};
    const mapf::tv4::Paths candidate{{{0,0},{1,0},{1,1},{1,2}},{{0,2},{0,1},{0,0},{1,0}}};
    // This example has no CT constraints, so the predicate is vacuously true.
    const auto bypass=mapf::tv4::evaluate_bypass(b,parent,candidate,[](const mapf::tv4::Paths&){return true;});
    std::cout << "bypass=" << bypass.accepted << " conflicts=" << bypass.parent_conflicts
              << " -> " << bypass.candidate_conflicts << '\n';
    return check.valid && oracle.status==mapf::tv4::OracleStatus::solved && bypass.accepted ? 0 : 1;
}
