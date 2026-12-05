#include "conflictcount.hpp"
#include <iostream>
#include <random>
int main() {
    std::mt19937 rng(20261205);
    for(int trial=0;trial<5000;++trial) {
        std::vector<tv3::Path> paths(1+rng()%12);
        for(auto& p:paths) for(unsigned n=rng()%20;n;--n) p.push_back(rng()%9);
        auto count=mapf::tv4::group::count_conflicts(paths);
        if(count!=tv3::detect_all(paths).size()) return 1;
        auto agent=rng()%paths.size(); tv3::Path replacement;
        for(unsigned n=rng()%20;n;--n) replacement.push_back(rng()%9);
        auto updated=mapf::tv4::group::updated_conflicts(count,paths,agent,replacement);
        paths[agent]=replacement;
        if(updated!=tv3::detect_all(paths).size()) return 2;
    }
    std::cout<<"5000 full and incremental conflict differential checks passed\n";
}
