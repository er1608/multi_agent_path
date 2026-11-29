#pragma once
#include "core/instance.h"
#include "core/types.h"
#include "tv4/types.hpp"
#include "tv4/validator.hpp"
#include <stdexcept>
#include <utility>
namespace mapf::tv4::core_bridge {
inline Position position(const mapf::Grid& grid, int cell) {
    if(cell<0 || cell>=grid.size()) throw std::invalid_argument("core cell outside grid");
    return {grid.row(cell),grid.col(cell)};
}
inline Instance convert(const mapf::Instance& source) {
    const auto& g=source.grid;
    Instance out;
    out.grid.assign(g.height(),std::string(g.width(),'#'));
    for(int v=0;v<g.size();++v) if(g.passable(v)) out.grid[g.row(v)][g.col(v)]='.';
    for(const auto& a:source.agents) {
        out.starts.push_back(position(g,a.start)); out.goals.push_back(position(g,a.goal));
    }
    return out;
}
inline Paths convert(const mapf::Grid& grid,const std::vector<mapf::Path>& source) {
    Paths out;
    for(const auto& p:source) {
        Path path;
        for(int cell:p) path.push_back(position(grid,cell));
        out.push_back(std::move(path));
    }
    return out;
}
inline std::vector<Constraint> convert(const mapf::Grid& grid,const std::vector<mapf::Constraint>& source) {
    std::vector<Constraint> out;
    for(const auto& c:source) {
        if(c.agent<0 || c.timestep<0) throw std::invalid_argument("negative core constraint");
        const bool edge=c.type==mapf::ConstraintType::Edge;
        if(!edge && c.type!=mapf::ConstraintType::Vertex) throw std::invalid_argument("unknown constraint type");
        out.push_back({static_cast<std::size_t>(c.agent),static_cast<std::size_t>(c.timestep),
                       edge?position(grid,c.from):Position{},position(grid,c.to),edge});
    }
    return out;
}
inline ValidationResult validate(const mapf::Instance& source,const std::vector<mapf::Path>& paths,
                                 const std::vector<mapf::Constraint>& constraints={}) {
    try {
        return validate_with_constraints(convert(source),convert(source.grid,paths),convert(source.grid,constraints));
    } catch(const std::invalid_argument& e) { return {false,e.what(),0,0}; }
}
}
