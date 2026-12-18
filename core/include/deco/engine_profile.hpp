#pragma once

#include <string>
#include <string_view>
#include <vector>

namespace deco {

enum class GfLowAnchor { DeepestCeiling, FirstStop };

// Environment and model choices behind a calculation. Generated from
// src/deco_model/engine_profiles.py so both engines share one definition.
struct EngineProfile {
    std::string id;
    std::string name;
    std::string table_id;
    double surface_pressure_bar;
    double bar_per_meter;
    double water_vapor_pressure_bar;
    double air_o2_fraction;
    double surface_tissue_inert_fraction;
    GfLowAnchor gf_low_anchor;
};

const std::vector<EngineProfile>& engine_profiles();
// Throws std::invalid_argument for an unknown id.
const EngineProfile& engine_profile_by_id(std::string_view id);

namespace generated {
const std::vector<EngineProfile>& engine_profiles();
}

}  // namespace deco
