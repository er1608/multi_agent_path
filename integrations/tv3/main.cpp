#include "cbs.hpp"
#include "mapf/instance_io.hpp"
#include "tv3_bridge.hpp"
#include "tv4/json.hpp"
#include "tv4/validator.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
namespace t4=mapf::tv4;
int main(int argc,char** argv) {
    try {
        if(argc==2 && std::string(argv[1])=="--help") {
            std::cout<<"tv4_cbs --instance file.inst --solver cbs --conflict first|earliest|cardinal "
                        "--bypass on|off --timeout 10 [--output file.json]\n"; return 0;
        }
        std::map<std::string,std::string> args;
        const std::vector<std::string> allowed={"--instance","--solver","--conflict","--bypass","--timeout", "--output","--w","--seed"};
        for(int i=1;i<argc;i+=2) {
            if(i+1>=argc || std::find(allowed.begin(),allowed.end(),argv[i])==allowed.end() || args.count(argv[i]))
                throw std::runtime_error("unknown, duplicate or missing option");
            args[argv[i]]=argv[i+1];
        }
        if(!args.count("--instance")) throw std::runtime_error("missing --instance");
        if(args.count("--solver") && args.at("--solver")!="cbs") throw std::runtime_error("CBS only; ECBS is not implemented");
        const auto policy=args.count("--conflict")?args.at("--conflict"):"earliest";
        const auto parsed=mapf::parse_policy(policy);
        if(!parsed) throw std::runtime_error("invalid conflict policy");
        const auto bypass=args.count("--bypass")?args.at("--bypass"):"off";
        if(bypass!="off" && bypass!="on") throw std::runtime_error("--bypass must be on or off");
        mapf::CbsOptions options; options.policy=*parsed; options.bypass=bypass=="on";
        if(args.count("--timeout")) {
            std::size_t used=0; options.timeout_s=std::stod(args.at("--timeout"),&used);
            if(used!=args.at("--timeout").size()) throw std::runtime_error("invalid timeout");
        }
        if(!std::isfinite(options.timeout_s) || options.timeout_s<=0 || options.timeout_s>86400) throw std::runtime_error("timeout must be finite and in (0,86400]");
        // --w and --seed exist for TV3 runner compatibility; CBS stays optimal and deterministic.
        if(args.count("--w") && args.at("--w")!="1" && args.at("--w")!="1.0")
            throw std::runtime_error("CBS expects w=1");
        const auto instance=mapf::read_instance(args.at("--instance"));
        const auto converted=t4::tv3_bridge::convert(instance);
        const auto input_error=t4::instance_error(converted);
        if(!input_error.empty()) throw std::runtime_error(input_error);
        const auto result=mapf::solve_cbs(instance,options);
        const auto paths=t4::tv3_bridge::convert(instance.grid,result.paths);
        const auto checked=result.status=="success"?t4::validate(converted,paths):t4::ValidationResult{};
        const bool valid=checked.valid && static_cast<long long>(checked.soc)==result.cost;
        const std::string status=result.status=="success" && !valid?"invalid":result.status;
        std::ostringstream out; out<<std::setprecision(12);
        out<<"{\"solver_impl\":\"tv4-bypass-on-tv3-harness\",\"status\":"<<t4::json_quote(status)
           <<",\"valid\":"<<(valid?"true":"false")<<",\"validity\":"<<(valid?"true":"false")
           <<",\"validation_source\":\"independent_tv4\",\"conflict_policy\":"<<t4::json_quote(policy)
           <<",\"bypass\":"<<t4::json_quote(bypass)<<",\"cost\":";
        if(valid) out<<checked.soc; else out<<"null";
        out<<",\"makespan\":"; if(valid) out<<checked.makespan; else out<<"null";
        out<<",\"certified_lb\":";
        if(valid) out<<result.cost; else if(result.independent_lb>=0) out<<result.independent_lb; else out<<"null";
        out<<",\"lb_source\":"<<t4::json_quote(valid?"optimal":"independent")
           <<",\"independent_lb\":"<<result.independent_lb<<",\"frontier_lb\":null"
           <<",\"runtime\":"<<result.runtime_s<<",\"expanded\":"<<result.expanded
           <<",\"generated\":"<<result.generated<<",\"ll_calls\":"<<result.ll_calls
           <<",\"ll_expanded\":"<<result.ll_expanded<<",\"bypass_attempts\":"<<result.bypass_attempts
           <<",\"bypass_accepted\":"<<result.bypass_accepted<<",\"bypass_s\":"<<result.bypass_s
           <<",\"peak_memory_kb\":"<<static_cast<long long>(mapf::peak_memory_mb()*1024)
           <<",\"paths_format\":\"row_col\",\"paths\":[";
        for(std::size_t i=0;i<paths.size();++i) {
            if(i) out<<',';
            out<<'[';
            for(std::size_t t=0;t<paths[i].size();++t) {
                if(t) out<<',';
                out<<'['<<paths[i][t].row<<','<<paths[i][t].col<<']';
            }
            out<<']';
        }
        out<<"]}";
        if(args.count("--output")) {
            std::ofstream file(args.at("--output"));
            file<<out.str()<<'\n';
            if(!file) throw std::runtime_error("cannot write output");
        }
        std::cout<<out.str()<<'\n';
        return status=="invalid" || status=="error"?2:0;
    } catch(const std::exception& e) {
        std::cerr<<"{\"status\":\"error\",\"message\":"<<t4::json_quote(e.what())<<"}\n";
        return 2;
    }
}
