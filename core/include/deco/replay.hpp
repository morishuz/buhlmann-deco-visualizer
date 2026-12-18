#pragma once

#include <vector>

#include "deco/physics.hpp"
#include "deco/tables.hpp"
#include "deco/tissue_model.hpp"

namespace deco {

struct ProfileSegment {
    double end_depth_m;
    double elapsed_min;
    Gas gas;
};

struct ProfileSample {
    double time_min;
    double depth_m;
    Gas gas;
    CompartmentArray n2_bar;
    CompartmentArray he_bar;
};

// Replays linear segments from the surface, sampling at each multiple of
// sample_interval_min and at each segment end. Mirrors deco_model.profiles.replay_profile.
std::vector<ProfileSample> replay_profile(const std::vector<ProfileSegment>& segments,
                                          TissueModel& model,
                                          double sample_interval_min = 1.0);

}  // namespace deco
