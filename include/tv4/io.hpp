#pragma once
#include "tv4/types.hpp"
#include <iosfwd>
namespace mapf::tv4 {
Instance read_instance(std::istream&);
Paths read_paths(std::istream&);
void write_paths(std::ostream&,const Paths&);
}
