#include <algorithm>
#include <cctype>
#include <stdexcept>
#include <string>

#include "deco/engine_profile.hpp"
#include "deco/tables.hpp"

namespace deco {
namespace {

std::string lower(std::string_view text) {
    std::string out(text);
    std::transform(out.begin(), out.end(), out.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return out;
}

}  // namespace

const std::vector<BuhlmannTable>& tables() { return generated::tables(); }

const BuhlmannTable& table_by_id(std::string_view id) {
    for (const auto& table : tables()) {
        if (table.id == id) {
            return table;
        }
    }
    throw std::invalid_argument("Unknown Bühlmann table '" + std::string(id) + "'");
}

const std::string& table_id_for_subsurface_label(std::string_view label) {
    const std::string wanted = lower(label);
    for (const auto& table : tables()) {
        if (!table.subsurface_label.empty() && lower(table.subsurface_label) == wanted) {
            return table.id;
        }
    }
    throw std::invalid_argument("No bundled table carries the Subsurface label '" +
                                std::string(label) + "'");
}

const std::vector<EngineProfile>& engine_profiles() { return generated::engine_profiles(); }

const EngineProfile& engine_profile_by_id(std::string_view id) {
    for (const auto& profile : engine_profiles()) {
        if (profile.id == id) {
            return profile;
        }
    }
    throw std::invalid_argument("Unknown engine profile '" + std::string(id) + "'");
}

}  // namespace deco
