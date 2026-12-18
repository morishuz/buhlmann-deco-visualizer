#include "deco/tissue_model.hpp"

#include <algorithm>
#include <stdexcept>

namespace deco {

TissueModel::TissueModel(const EngineProfile& profile, const BuhlmannTable* table)
    : profile_(&profile),
      table_(table != nullptr ? table : &table_by_id(profile.table_id)),
      gas_{profile.air_o2_fraction, 0.0} {
    reset();
}

void TissueModel::reset() {
    const double dry =
        std::max(profile_->surface_pressure_bar - profile_->water_vapor_pressure_bar, 0.0);
    n2_.fill(dry * profile_->surface_tissue_inert_fraction);
    he_.fill(0.0);
    elapsed_min_ = 0.0;
}

void TissueModel::set_gas(const Gas& gas) {
    validate_gas(gas);
    gas_ = gas;
}

void TissueModel::set_state(const CompartmentArray& n2_bar, const CompartmentArray& he_bar) {
    n2_ = n2_bar;
    he_ = he_bar;
}

InspiredPressures TissueModel::inspired(double depth_m, const Gas& gas) const {
    return inspired_inert_pressures_bar(depth_m, gas, profile_->water_vapor_pressure_bar,
                                        profile_->surface_pressure_bar, profile_->bar_per_meter);
}

void TissueModel::step(double depth_m, double elapsed_min, std::optional<Gas> gas) {
    if (elapsed_min < 0.0) {
        throw std::invalid_argument("elapsed_min must be non-negative");
    }
    const auto target = inspired(depth_m, gas.value_or(gas_));
    for (std::size_t i = 0; i < kCompartments; ++i) {
        n2_[i] = haldane_update(n2_[i], target.n2, table_->n2_half_time_min[i], elapsed_min);
        he_[i] = haldane_update(he_[i], target.he, table_->he_half_time_min[i], elapsed_min);
    }
    elapsed_min_ += elapsed_min;
}

void TissueModel::step_depth_change(double start_depth_m, double end_depth_m, double elapsed_min,
                                    std::optional<Gas> gas) {
    if (elapsed_min < 0.0) {
        throw std::invalid_argument("elapsed_min must be non-negative");
    }
    const Gas& breathed = gas ? *gas : gas_;
    const auto start = inspired(start_depth_m, breathed);
    const auto end = inspired(end_depth_m, breathed);
    for (std::size_t i = 0; i < kCompartments; ++i) {
        n2_[i] = schreiner_update(n2_[i], start.n2, end.n2, table_->n2_half_time_min[i],
                                  elapsed_min);
        he_[i] = schreiner_update(he_[i], start.he, end.he, table_->he_half_time_min[i],
                                  elapsed_min);
    }
    elapsed_min_ += elapsed_min;
}

CompartmentArray TissueModel::tolerated_ambient_pressure_bar(double gf) const {
    CompartmentArray tolerated{};
    for (std::size_t i = 0; i < kCompartments; ++i) {
        const double total = n2_[i] + he_[i];
        double a = table_->n2_a[i];
        double b = table_->n2_b[i];
        if (total > 0.0) {
            a = (table_->n2_a[i] * n2_[i] + table_->he_a[i] * he_[i]) / total;
            b = (table_->n2_b[i] * n2_[i] + table_->he_b[i] * he_[i]) / total;
        }
        tolerated[i] = (total - a * gf) / (gf / b - gf + 1.0);
    }
    return tolerated;
}

std::size_t TissueModel::leading_compartment(double gf) const {
    const auto tolerated = tolerated_ambient_pressure_bar(gf);
    return static_cast<std::size_t>(
        std::max_element(tolerated.begin(), tolerated.end()) - tolerated.begin());
}

double TissueModel::ceiling_depth_m(double gf) const {
    const auto tolerated = tolerated_ambient_pressure_bar(gf);
    const double deepest = *std::max_element(tolerated.begin(), tolerated.end());
    return std::max((deepest - profile_->surface_pressure_bar) / profile_->bar_per_meter, 0.0);
}

}  // namespace deco
