#pragma once

#include <array>
#include <string>
#include <string_view>
#include <vector>

namespace deco {

inline constexpr std::size_t kCompartments = 16;
using CompartmentArray = std::array<double, kCompartments>;

// Bühlmann ZH-L16 coefficients. Generated from src/deco_model/tables/*.yaml.
struct BuhlmannTable {
    std::string id;
    std::string name;
    // Label Subsurface uses for this table, or empty.
    std::string subsurface_label;
    CompartmentArray n2_half_time_min;
    CompartmentArray n2_a;
    CompartmentArray n2_b;
    CompartmentArray he_half_time_min;
    CompartmentArray he_a;
    CompartmentArray he_b;
};

const std::vector<BuhlmannTable>& tables();
// Throws std::invalid_argument for an unknown id.
const BuhlmannTable& table_by_id(std::string_view id);
// Maps a Subsurface label such as "ZHL-16b" to a bundled table id.
const std::string& table_id_for_subsurface_label(std::string_view label);

namespace generated {
const std::vector<BuhlmannTable>& tables();
}

}  // namespace deco
