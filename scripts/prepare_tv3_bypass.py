#!/usr/bin/env python3
"""Prepare a build-only TV3 harness copy with TV4 Bypass; leave upstream unchanged."""
import argparse
import hashlib
import json
from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('TV3 harness changed; review patch anchor: '+old[:90])
    return text.replace(old, new, 1)


def prepare(source, output):
    source, output = Path(source), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    header = (source/'harness/cbs.hpp').read_text()
    cpp = (source/'harness/cbs.cpp').read_text()
    header = replace_once(header, 'struct CbsOptions {', 'struct CbsOptions {\n    bool bypass = false;')
    header = replace_once(header, 'struct CbsResult {', 'struct CbsResult {\n    long long bypass_attempts = 0, bypass_accepted = 0;\n    double bypass_s = 0;')
    cpp = replace_once(cpp, '#include "cbs.hpp"', '#include "cbs.hpp"\n#include "tv4/bypass.hpp"\n#include "tv3_bridge.hpp"')
    cpp = replace_once(cpp, '        for (int side = 0; side < 2; ++side) {',
        '        std::vector<std::shared_ptr<CTNode>> pending;\n        bool adopted = false;\n        for (int side = 0; side < 2; ++side) {')
    cpp = replace_once(cpp, '''            open.push(std::move(child));
            ++r.generated;''', r'''            if (opt.bypass && child->cost == node->cost) {
                const auto bypass_start = Clock::now();
                ++r.bypass_attempts;
                std::vector<Path> candidate;
                for (const auto& p : child->paths) candidate.push_back(*p);
                const auto check_parent_constraints = [&](const mapf::tv4::Paths&) {
                    for (const CTNode* n = node.get(); n && n->con.agent >= 0; n = n->parent.get()) {
                        const auto& con = n->con;
                        const auto& p = candidate.at(static_cast<size_t>(con.agent));
                        if (location_at(p, con.t) == con.v &&
                            (!con.edge || location_at(p, con.t - 1) == con.u)) return false;
                    }
                    return true;
                };
                const auto decision = mapf::tv4::evaluate_bypass(
                    mapf::tv4::tv3_bridge::convert(inst),
                    mapf::tv4::tv3_bridge::convert(inst.grid, cur_paths),
                    mapf::tv4::tv3_bridge::convert(inst.grid, candidate), check_parent_constraints);
                r.bypass_s += std::chrono::duration<double>(Clock::now() - bypass_start).count();
                if (decision.accepted) {
                    // Copy the PARENT node and its constraint chain. Never adopt
                    // the child's added constraint while discarding its sibling.
                    auto replacement = std::make_shared<CTNode>(*node);
                    replacement->paths = child->paths;
                    replacement->conflicts = child->conflicts;
                    if (cardinal) replacement->mdds.assign(static_cast<size_t>(k), nullptr);
                    replacement->id = next_id++;
                    open.push(std::move(replacement));
                    ++r.generated; ++r.bypass_accepted;
                    adopted = true;
                    break;
                }
            }
            pending.push_back(std::move(child));''')
    cpp = replace_once(cpp, '''        }
    }
    return finish("infeasible");''', '''        }
        if (!adopted) for (auto& child : pending) {
            open.push(std::move(child)); ++r.generated;
        }
    }
    return finish("infeasible");''')
    (output/'cbs.hpp').write_text(header)
    (output/'cbs.cpp').write_text(cpp)
    provenance = {str(p.relative_to(source)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (source/'harness/cbs.hpp', source/'harness/cbs.cpp')}
    (output/'provenance.json').write_text(json.dumps({'source': str(source.resolve()),
                                                   'source_sha256': provenance}, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('output')
    args = parser.parse_args()
    prepare(args.source, args.output)
