#include "deco/physics.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace deco {

void validate_gas(const Gas& gas) {
    if (gas.o2 < 0.0 || gas.he < 0.0) {
        throw std::invalid_argument("gas fractions must be non-negative");
    }
    if (gas.o2 + gas.he > 1.0) {
        throw std::invalid_argument("oxygen and helium fractions cannot exceed 1.0");
    }
}

double ambient_pressure_bar(double depth_m, double surface_pressure_bar, double bar_per_meter) {
    return surface_pressure_bar + std::max(depth_m, 0.0) * bar_per_meter;
}

InspiredPressures inspired_inert_pressures_bar(double depth_m, const Gas& gas,
                                               double water_vapor_pressure_bar,
                                               double surface_pressure_bar,
                                               double bar_per_meter) {
    const double dry = std::max(
        ambient_pressure_bar(depth_m, surface_pressure_bar, bar_per_meter) -
            water_vapor_pressure_bar,
        0.0);
    return {dry * gas.n2(), dry * gas.he};
}

double haldane_update(double initial_bar, double inspired_bar, double half_time_min,
                      double elapsed_min) {
    if (elapsed_min <= 0.0) {
        return initial_bar;
    }
    const double k = std::log(2.0) / half_time_min;
    return initial_bar + (inspired_bar - initial_bar) * (1.0 - std::exp(-k * elapsed_min));
}

double schreiner_update(double initial_bar, double start_inspired_bar, double end_inspired_bar,
                        double half_time_min, double elapsed_min) {
    if (elapsed_min <= 0.0) {
        return initial_bar;
    }
    const double rate = (end_inspired_bar - start_inspired_bar) / elapsed_min;
    if (std::abs(rate) < 1e-12) {
        return haldane_update(initial_bar, start_inspired_bar, half_time_min, elapsed_min);
    }
    const double k = std::log(2.0) / half_time_min;
    return start_inspired_bar + rate * (elapsed_min - 1.0 / k) -
           (start_inspired_bar - initial_bar - rate / k) * std::exp(-k * elapsed_min);
}

}  // namespace deco
