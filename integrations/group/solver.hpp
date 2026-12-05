#pragma once
#include "core/instance.h"
#include "core/solve_result.h"
#include <string>
namespace mapf::tv4::group {
struct Options {double timeout=60;double w=1.1;std::string policy="earliest";bool bypass=false;std::size_t max_nodes=50000;};
struct Result {mapf::SolveResult solve;std::uint64_t bypass_attempts=0,bypass_accepted=0;double bypass_seconds=0;};
Result solve_cbs(const mapf::Instance&,const Options&);
Result solve_ecbs(const mapf::Instance&,const Options&);
}
