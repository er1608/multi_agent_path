#pragma once
#include "tv4/types.hpp"
#include <functional>
#include <string>
namespace mapf::tv4 {
struct BypassResult {
    bool accepted = false;
    std::size_t parent_conflicts = 0, candidate_conflicts = 0;
    std::string message;
};
// Accept equal per-agent costs and fewer conflicts. The predicate checks all
// parent constraints; the caller handles CT updates.
BypassResult evaluate_bypass(const Instance&, const Paths& parent, const Paths& candidate,
                            const std::function<bool(const Paths&)>& satisfies_parent_constraints);
}
