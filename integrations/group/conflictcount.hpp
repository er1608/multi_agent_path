#pragma once
#include "tv3/conflict.hpp"
#include <algorithm>
#include <cstddef>
namespace mapf::tv4::group {
// Match detect_all's pair-specific horizon and stay-at-target semantics,
// without materializing one Conflict object per collision.
inline std::size_t pair_conflicts(const tv3::Path& a, const tv3::Path& b) {
    if(a.empty() || b.empty()) return 0;
    std::size_t count=0;
    const auto horizon=std::max(a.size(),b.size());
    for(std::size_t t=0;t<horizon;++t) {
        auto x=a[std::min(t,a.size()-1)], y=b[std::min(t,b.size()-1)];
        if(x==y) ++count;
        else if(t) {
            auto u=a[std::min(t-1,a.size()-1)], v=b[std::min(t-1,b.size()-1)];
            if(u==y && v==x && u!=x) ++count;
        }
    }
    return count;
}
inline std::size_t count_conflicts(const std::vector<tv3::Path>& paths) {
    std::size_t count=0;
    for(std::size_t i=0;i<paths.size();++i)
        for(std::size_t j=i+1;j<paths.size();++j) count+=pair_conflicts(paths[i],paths[j]);
    return count;
}
inline std::size_t updated_conflicts(std::size_t previous,
    const std::vector<tv3::Path>& paths, std::size_t agent, const tv3::Path& replacement) {
    // Only this agent's pairs can change: O(k*T), O(1) auxiliary storage.
    for(std::size_t j=0;j<paths.size();++j) if(j!=agent) {
        previous-=pair_conflicts(paths[agent],paths[j]);
        previous+=pair_conflicts(replacement,paths[j]);
    }
    return previous;
}
}
