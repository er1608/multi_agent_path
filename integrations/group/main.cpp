#include "solver.hpp"
#include "bridge.hpp"
#include "tv4/io.hpp"
#include "tv4/json.hpp"
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <sys/resource.h>
namespace t4=mapf::tv4;
namespace group=mapf::tv4::group;
long long integer(const std::string& s) {
    std::size_t used=0;auto x=std::stoll(s,&used);
    if(used!=s.size() || x<0)throw std::invalid_argument("expected nonnegative integer");
    return x;
}
double real(const std::string& s) {
    std::size_t used=0;auto x=std::stod(s,&used);
    if(used!=s.size() || !std::isfinite(x))throw std::invalid_argument("expected finite number");
    return x;
}
mapf::Instance load(const std::map<std::string,std::string>& args) {
    if(args.count("--instance")) {
        if(args.count("--map") || args.count("--scen") || args.count("--agents"))throw std::invalid_argument("choose instance OR map/scen/agents");
        const auto path=std::filesystem::path(args.at("--instance"));std::ifstream file(path);
        if(!file)throw std::runtime_error("cannot open instance");
        std::string first;file>>first;file.clear();file.seekg(0);
        if(first=="mapf-instance") {
            int version=0,k=0;std::string magic,key,map_name;
            file>>magic>>version>>key>>map_name;
            if(version!=1 || key!="map")throw std::invalid_argument("bad .inst header");
            auto grid=mapf::load_map((path.parent_path()/map_name).string());
            file>>key>>k;if(key!="agents" || k<=0)throw std::invalid_argument("bad agents count");
            mapf::Instance in{std::move(grid),{}};
            for(int i=0;i<k;++i) {
                int sx,sy,gx,gy;
                if(!(file>>sx>>sy>>gx>>gy) || !in.grid.in_bounds(sy,sx) || !in.grid.in_bounds(gy,gx))throw std::invalid_argument("bad agent coordinates");
                in.agents.push_back({in.grid.cell(sy,sx),in.grid.cell(gy,gx)});
            }
            std::string extra;if(file>>extra)throw std::invalid_argument("trailing instance data");return in;
        }
        const auto internal=t4::read_instance(file);auto rows=internal.grid;
        for(auto& row:rows)std::replace(row.begin(),row.end(),'#','@');
        mapf::Instance in{mapf::grid_from_rows(rows),{}};
        for(std::size_t i=0;i<internal.starts.size();++i)in.agents.push_back({in.grid.cell(internal.starts[i].row,internal.starts[i].col),in.grid.cell(internal.goals[i].row,internal.goals[i].col)});
        return in;
    }
    if(!args.count("--map") || !args.count("--scen") || !args.count("--agents"))throw std::invalid_argument("need --map --scen --agents");
    const auto k=integer(args.at("--agents"));if(k<=0 || k>100000)throw std::invalid_argument("invalid agent count");
    return mapf::load_instance(args.at("--map"),args.at("--scen"),static_cast<int>(k));
}
int main(int argc,char** argv) {
    std::map<std::string,std::string> args;
    try {
        if(argc==1 || (argc==2 && std::string(argv[1])=="--help")) {
            std::cout<<"group_solver --map FILE.map --scen FILE.scen --agents K [OR --instance FILE.mapf|FILE.inst]\n"
                     <<"--solver cbs|ecbs --w 1.1 --conflict first|earliest|cardinal --bypass on|off\n"
                     <<"--timeout 60 --seed 0 --max-nodes 50000 --output result.json\n";return 0;
        }
        const std::vector<std::string> allowed={"--map","--scen","--agents","--instance","--solver","--w","--conflict","--bypass","--timeout","--seed","--max-nodes","--output"};
        for(int i=1;i<argc;i+=2) {
            if(i+1>=argc || std::find(allowed.begin(),allowed.end(),argv[i])==allowed.end() || args.count(argv[i]))throw std::invalid_argument("unknown, duplicate or missing option");
            args[argv[i]]=argv[i+1];
        }
        const auto solver=args.count("--solver")?args.at("--solver"):"cbs";
        if(solver!="cbs" && solver!="ecbs")throw std::invalid_argument("solver must be cbs or ecbs");
        group::Options options;options.w=solver=="cbs"?1:1.1;
        if(args.count("--w"))options.w=real(args.at("--w"));
        if(args.count("--timeout"))options.timeout=real(args.at("--timeout"));
        if(options.timeout<=0 || options.timeout>86400 || options.w<1)throw std::invalid_argument("invalid timeout or w");
        if(solver=="cbs" && options.w!=1)throw std::invalid_argument("CBS requires w=1");
        if(args.count("--conflict"))options.policy=args.at("--conflict");
        if(options.policy!="first" && options.policy!="earliest" && options.policy!="cardinal")throw std::invalid_argument("invalid conflict policy");
        const auto bypass=args.count("--bypass")?args.at("--bypass"):"off";
        if(bypass!="on" && bypass!="off")throw std::invalid_argument("invalid bypass option");
        options.bypass=bypass=="on";
        if(solver=="ecbs" && (options.policy=="cardinal" || options.bypass))throw std::invalid_argument("cardinal/bypass are implemented only for optimal CBS");
        if(args.count("--max-nodes"))options.max_nodes=integer(args.at("--max-nodes"));
        const auto seed=args.count("--seed")?integer(args.at("--seed")):0;
        const auto in=load(args);const auto converted=t4::core_bridge::convert(in);
        const auto error=t4::instance_error(converted);if(!error.empty())throw std::invalid_argument(error);
        const auto found=solver=="cbs"?group::solve_cbs(in,options):group::solve_ecbs(in,options);
        const auto& r=found.solve;const auto checked=r.status==mapf::SolveStatus::Solved?t4::core_bridge::validate(in,r.paths):t4::ValidationResult{};
        const bool valid=checked.valid && r.soc && static_cast<int>(checked.soc)==*r.soc;
        std::string status=r.status==mapf::SolveStatus::Solved?(valid?"solved":"invalid"):
            r.status==mapf::SolveStatus::Timeout?"timeout":r.status==mapf::SolveStatus::NoSolution?"no_solution":
            r.error.find("resource_limit:")==0?"resource_limit":"error";
        rusage usage{};getrusage(RUSAGE_SELF,&usage);
        std::ostringstream json;json<<std::setprecision(12);
        json<<"{\"schema_version\":\"aa-1\",\"solver\":"<<t4::json_quote(solver)<<",\"w\":"<<options.w
            <<",\"seed\":"<<seed<<",\"deterministic\":true,\"status\":"<<t4::json_quote(status)
            <<",\"solver_impl\":"<<t4::json_quote(solver=="cbs"?"tv1-Astar+tv3-conflicts+tv4-CBS-integration":"tv2-ECBS+tv4-audit")
            <<",\"validation_source\":\"independent_tv4\",\"validity\":"<<(valid?"true":"false")<<",\"cost\":";
        if(valid)json<<checked.soc;else json<<"null";
        json<<",\"makespan\":";if(valid)json<<checked.makespan;else json<<"null";
        auto number=[&](const char* name,const std::optional<int>& value){json<<",\""<<name<<"\":";if(value)json<<*value;else json<<"null";};
        number("lb_independent",r.lb_independent);number("lb_frontier",r.lb_frontier);number("certified_lb",r.lb_certified);
        json<<",\"lb_source\":"<<t4::json_quote(r.lb_source)<<",\"frontier_consistent\":";
        if(r.frontier_consistent)json<<(*r.frontier_consistent?"true":"false");else json<<"null";
        json<<",\"runtime\":"<<r.runtime_s<<",\"runtime_lowlevel_s\":";
        if(solver=="cbs")json<<r.runtime_lowlevel_s;else json<<"null";
        json<<",\"runtime_detect_s\":";if(solver=="cbs")json<<r.runtime_detect_s;else json<<"null";
        json<<",\"hl_expanded\":"<<r.hl_expanded<<",\"hl_generated\":"<<r.hl_generated
            <<",\"hl_selected\":"<<(r.hl_expanded+(r.status==mapf::SolveStatus::Solved?1:0))
            <<",\"ll_calls\":"<<r.ll_calls<<",\"ll_expanded\":"<<r.ll_expanded<<",\"ll_generated\":"<<r.ll_generated
            <<",\"bypass_attempts\":"<<found.bypass_attempts<<",\"bypass_accepted\":"<<found.bypass_accepted
            <<",\"bypass_s\":"<<found.bypass_seconds<<",\"peak_memory_kb\":"<<usage.ru_maxrss
            <<",\"message\":"<<t4::json_quote(r.error.empty() && !valid && r.status==mapf::SolveStatus::Solved?checked.reason:r.error)
            <<",\"paths_format\":\"row_col\",\"paths\":[";
        auto paths=t4::core_bridge::convert(in.grid,r.paths);
        for(std::size_t i=0;i<paths.size();++i) {
            if(i)json<<',';
            json<<'[';
            for(std::size_t t=0;t<paths[i].size();++t){if(t)json<<',';json<<'['<<paths[i][t].row<<','<<paths[i][t].col<<']';}json<<']';
        }
        json<<"]}";
        if(args.count("--output")){std::ofstream out(args.at("--output"));out<<json.str()<<'\n';if(!out)throw std::runtime_error("cannot write result");}
        std::cout<<json.str()<<'\n';return status=="error" || status=="invalid"?2:0;
    } catch(const std::exception& e) {
        auto status=dynamic_cast<const std::bad_alloc*>(&e)?"resource_limit":"error";
        std::string result="{\"status\":"+t4::json_quote(status)+",\"message\":"+t4::json_quote(e.what())+"}";
        if(args.count("--output")){std::ofstream out(args.at("--output"));out<<result<<'\n';}
        std::cerr<<result<<'\n';return 2;
    }
}
