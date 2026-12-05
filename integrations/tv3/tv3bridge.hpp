#pragma once
#include "mapf/types.hpp"
#include "tv4/types.hpp"
#include <stdexcept>
#include <utility>
namespace mapf::tv4::tv3_bridge {
inline Position position(const mapf::Grid& g,int cell) {
    if(cell<0 || cell>=g.width*g.height) throw std::invalid_argument("TV3 cell outside grid");
    return {g.y_of(cell),g.x_of(cell)};
}
inline Instance convert(const mapf::Instance& source) {
    Instance out;
    const auto& g=source.grid;
    out.grid.assign(g.height,std::string(g.width,'#'));
    for(int y=0;y<g.height;++y) for(int x=0;x<g.width;++x)
        if(g.free(x,y)) out.grid[y][x]='.';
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
}
