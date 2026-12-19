// Unit tests for the C++ core. Cross-engine parity with the Python model is
// checked separately by tests/test_core_parity.py.

#include <cmath>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#include "deco/replay.hpp"

namespace {

struct Test {
    std::string name;
    std::function<void()> body;
};

std::vector<Test>& registry() {
    static std::vector<Test> tests;
    return tests;
}

struct Register {
    Register(std::string name, std::function<void()> body) {
        registry().push_back({std::move(name), std::move(body)});
    }
};

#define TEST(name)                                   \
    void name();                                     \
    const Register register_##name(#name, name);     \
    void name()

void check(bool condition, const std::string& what) {
    if (!condition) {
        throw std::runtime_error(what);
    }
}

void check_near(double actual, double expected, double tolerance, const std::string& what) {
    if (std::abs(actual - expected) > tolerance) {
        throw std::runtime_error(what + ": got " + std::to_string(actual) + ", expected " +
                                 std::to_string(expected));
    }
}

TEST(one_half_time_moves_halfway) {
    check_near(deco::haldane_update(1.0, 3.0, 8.0, 8.0), 2.0, 1e-12, "haldane");
}

TEST(schreiner_matches_haldane_for_constant_inspired) {
    check_near(deco::schreiner_update(1.0, 3.0, 3.0, 8.0, 8.0), 2.0, 1e-12, "schreiner flat");
}

TEST(tables_have_published_names) {
    check(deco::table_by_id("zhl16c").n2_a[4] == 0.62, "zhl16c a5");
    check(deco::table_by_id("zhl16b").n2_a[4] == 0.6667, "zhl16b a5");
    check(deco::table_id_for_subsurface_label("ZHL-16b") == "zhl16c", "subsurface label");
}

TEST(unknown_ids_throw) {
    bool threw = false;
    try {
        deco::engine_profile_by_id("vpm");
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    check(threw, "unknown profile throws");
}

TEST(truthful_profile_starts_in_equilibrium) {
    deco::TissueModel model(deco::engine_profile_by_id("truthful"));
    const double before = model.n2_bar()[0];
    model.step(0.0, 600.0);
    check_near(model.n2_bar()[0], before, 1e-12, "equilibrium");
}

TEST(subsurface_profile_on_gasses_at_surface) {
    deco::TissueModel model(deco::engine_profile_by_id("subsurface"));
    const double before = model.n2_bar()[0];
    model.step(0.0, 600.0);
    check_near(model.n2_bar()[0] - before, (1.01325 - 0.0627) * 0.010, 1e-5, "on-gassing");
}

TEST(deep_dive_has_ceiling) {
    deco::TissueModel model(deco::engine_profile_by_id("subsurface"));
    std::vector<deco::ProfileSegment> dive = {{40.0, 2.0, {0.21, 0.0}}, {40.0, 25.0, {0.21, 0.0}}};
    const auto samples = deco::replay_profile(dive, model);
    check(samples.size() == 28, "one sample per minute plus start");
    check(model.ceiling_depth_m() > 0.0, "ceiling below surface");
    check(model.ceiling_depth_m(0.3) > model.ceiling_depth_m(), "lower GF, deeper ceiling");
}

}  // namespace

int main() {
    int failures = 0;
    for (const auto& test : registry()) {
        try {
            test.body();
            std::cout << "ok   " << test.name << '\n';
        } catch (const std::exception& error) {
            ++failures;
            std::cout << "FAIL " << test.name << ": " << error.what() << '\n';
        }
    }
    std::cout << registry().size() - failures << " passed, " << failures << " failed\n";
    return failures == 0 ? 0 : 1;
}
