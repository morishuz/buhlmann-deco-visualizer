// Replays a dive profile and prints tissue pressures as JSON.
//
// Input (stdin), one directive per line, '#' starts a comment:
//   profile subsurface          engine profile id (default: subsurface)
//   table zhl16b                optional table override
//   interval 1                  sample interval in minutes (default: 1)
//   segment 30 3 0.21 0         end depth m, minutes, O2 fraction, He fraction
//
// Used by tests/test_core_parity.py to compare the C++ core with the Python engine.

#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#include "deco/replay.hpp"

namespace {

void print_array(std::ostream& out, const deco::CompartmentArray& values) {
    out << '[';
    for (std::size_t i = 0; i < values.size(); ++i) {
        out << (i ? "," : "") << values[i];
    }
    out << ']';
}

}  // namespace

int main() {
    std::string profile_id = "subsurface";
    std::string table_id;
    double interval = 1.0;
    std::vector<deco::ProfileSegment> segments;

    std::string line;
    while (std::getline(std::cin, line)) {
        if (auto hash = line.find('#'); hash != std::string::npos) {
            line.erase(hash);
        }
        std::istringstream in(line);
        std::string keyword;
        if (!(in >> keyword)) {
            continue;
        }
        if (keyword == "profile") {
            in >> profile_id;
        } else if (keyword == "table") {
            in >> table_id;
        } else if (keyword == "interval") {
            in >> interval;
        } else if (keyword == "segment") {
            deco::ProfileSegment segment{};
            in >> segment.end_depth_m >> segment.elapsed_min >> segment.gas.o2 >> segment.gas.he;
            segments.push_back(segment);
        } else {
            std::cerr << "unknown directive: " << keyword << '\n';
            return 2;
        }
        if (in.fail()) {
            std::cerr << "could not parse line: " << line << '\n';
            return 2;
        }
    }

    try {
        const auto& profile = deco::engine_profile_by_id(profile_id);
        const deco::BuhlmannTable* table =
            table_id.empty() ? nullptr : &deco::table_by_id(table_id);
        deco::TissueModel model(profile, table);
        const auto samples = deco::replay_profile(segments, model, interval);

        std::cout << std::setprecision(17) << "{\"samples\":[";
        for (std::size_t i = 0; i < samples.size(); ++i) {
            const auto& s = samples[i];
            std::cout << (i ? "," : "") << "{\"time_min\":" << s.time_min
                      << ",\"depth_m\":" << s.depth_m << ",\"n2_bar\":";
            print_array(std::cout, s.n2_bar);
            std::cout << ",\"he_bar\":";
            print_array(std::cout, s.he_bar);
            std::cout << '}';
        }
        std::cout << "],\"ceiling_m\":" << model.ceiling_depth_m() << "}\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
