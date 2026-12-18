#include "deco/replay.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace deco {
namespace {

ProfileSample sample(double time_min, double depth_m, const Gas& gas, const TissueModel& model) {
    // Match Python's round(time_min, 10).
    const double rounded = std::round(time_min * 1e10) / 1e10;
    return {rounded, depth_m, gas, model.n2_bar(), model.he_bar()};
}

}  // namespace

std::vector<ProfileSample> replay_profile(const std::vector<ProfileSegment>& segments,
                                          TissueModel& model, double sample_interval_min) {
    if (sample_interval_min <= 0.0) {
        throw std::invalid_argument("sample_interval_min must be positive");
    }
    std::vector<ProfileSample> samples;
    samples.push_back(sample(0.0, 0.0, Gas{}, model));
    double depth = 0.0;
    double time = 0.0;

    for (const auto& segment : segments) {
        validate_gas(segment.gas);
        if (segment.elapsed_min < 0.0) {
            throw std::invalid_argument("segment elapsed_min must be non-negative");
        }
        if (segment.elapsed_min == 0.0) {
            depth = segment.end_depth_m;
            samples.push_back(sample(time, depth, segment.gas, model));
            continue;
        }
        const double start_time = time;
        const double start_depth = depth;
        const double end_time = time + segment.elapsed_min;

        while (time < end_time - 1e-12) {
            const double next_boundary =
                (std::floor(time / sample_interval_min) + 1.0) * sample_interval_min;
            double step = std::min(end_time - time, next_boundary - time);
            if (step <= 1e-12) {
                step = end_time - time;
            }
            const double next_time = time + step;
            const double progress = (next_time - start_time) / segment.elapsed_min;
            const double next_depth =
                start_depth + (segment.end_depth_m - start_depth) * progress;

            model.step_depth_change(depth, next_depth, step, segment.gas);
            depth = next_depth;
            time = next_time;
            samples.push_back(sample(time, depth, segment.gas, model));
        }
    }
    return samples;
}

}  // namespace deco
