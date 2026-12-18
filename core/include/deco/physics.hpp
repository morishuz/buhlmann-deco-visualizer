#pragma once

namespace deco {

struct Gas {
    double o2 = 0.209;
    double he = 0.0;
    double n2() const { return 1.0 - o2 - he; }
};

// Throws std::invalid_argument for negative fractions or o2 + he > 1.
void validate_gas(const Gas& gas);

double ambient_pressure_bar(double depth_m, double surface_pressure_bar, double bar_per_meter);

struct InspiredPressures {
    double n2;
    double he;
};

InspiredPressures inspired_inert_pressures_bar(double depth_m, const Gas& gas,
                                               double water_vapor_pressure_bar,
                                               double surface_pressure_bar,
                                               double bar_per_meter);

// Constant inspired pressure (Haldane).
double haldane_update(double initial_bar, double inspired_bar, double half_time_min,
                      double elapsed_min);

// Linearly changing inspired pressure (Schreiner).
double schreiner_update(double initial_bar, double start_inspired_bar, double end_inspired_bar,
                        double half_time_min, double elapsed_min);

}  // namespace deco
