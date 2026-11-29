#pragma once
#include <iomanip>
#include <sstream>
#include <string>
namespace mapf::tv4 {
inline std::string json_quote(const std::string& value) {
    std::ostringstream out; out << '"';
    for(unsigned char c:value) {
        if(c=='"' || c=='\\') out << '\\' << c;
        else if(c<32) out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << static_cast<int>(c);
        else out << c;
    }
    out << '"'; return out.str();
}
}
