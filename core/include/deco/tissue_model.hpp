#pragma once

#include <optional>

#include "deco/engine_profile.hpp"
#include "deco/physics.hpp"
#include "deco/tables.hpp"

namespace deco {

// 16-compartment Bühlmann tissue state with separate N2 and He loadings.
// Mirrors deco_model.model.TissueModel.
class TissueModel {
public:
    explicit TissueModel(const EngineProfile& profile,
                         const BuhlmannTable* table = nullptr);

    void reset();

    // Advance at constant depth.
    void step(double depth_m, double elapsed_min, std::optional<Gas> gas = std::nullopt);
    // Advance over a linear depth change.
    void step_depth_change(double start_depth_m, double end_depth_m, double elapsed_min,
                           std::optional<Gas> gas = std::nullopt);

    // Lowest tolerated ambient pressure per compartment at one gradient factor.
    CompartmentArray tolerated_ambient_pressure_bar(double gf = 1.0) const;
    // Deepest tolerated ambient pressure over all compartments, as a depth (0 at surface).
    double ceiling_depth_m(double gf = 1.0) const;
    // Index of the compartment that sets the ceiling.
    std::size_t leading_compartment(double gf = 1.0) const;

    const CompartmentArray& n2_bar() const { return n2_; }
    const CompartmentArray& he_bar() const { return he_; }
    const EngineProfile& profile() const { return *profile_; }
    const BuhlmannTable& table() const { return *table_; }
    const Gas& gas() const { return gas_; }
    void set_gas(const Gas& gas);
    // Replace the tissue loadings, for example with a stored sample.
    void set_state(const CompartmentArray& n2_bar, const CompartmentArray& he_bar);
    double elapsed_min() const { return elapsed_min_; }

private:
    InspiredPressures inspired(double depth_m, const Gas& gas) const;

    const EngineProfile* profile_;
    const BuhlmannTable* table_;
    Gas gas_;
    CompartmentArray n2_{};
    CompartmentArray he_{};
    double elapsed_min_ = 0.0;
};

}  // namespace deco
