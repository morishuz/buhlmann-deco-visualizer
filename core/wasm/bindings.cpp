// Embind bindings for the web UI. Built only with Emscripten.

#include <emscripten/bind.h>
#include <emscripten/val.h>

#include <string>
#include <vector>

#include "deco/replay.hpp"

namespace {

using emscripten::val;

val to_array(const deco::CompartmentArray& values) {
    val out = val::array();
    for (double v : values) {
        out.call<void>("push", v);
    }
    return out;
}

val list_profiles() {
    val out = val::array();
    for (const auto& p : deco::engine_profiles()) {
        val item = val::object();
        item.set("id", p.id);
        item.set("name", p.name);
        item.set("tableId", p.table_id);
        item.set("surfacePressureBar", p.surface_pressure_bar);
        item.set("barPerMeter", p.bar_per_meter);
        item.set("waterVaporPressureBar", p.water_vapor_pressure_bar);
        item.set("airO2Fraction", p.air_o2_fraction);
        item.set("surfaceTissueInertFraction", p.surface_tissue_inert_fraction);
        item.set("gfLowAnchor", std::string(p.gf_low_anchor == deco::GfLowAnchor::FirstStop
                                                ? "first_stop"
                                                : "deepest_ceiling"));
        out.call<void>("push", item);
    }
    return out;
}

val list_tables() {
    val out = val::array();
    for (const auto& t : deco::tables()) {
        val item = val::object();
        item.set("id", t.id);
        item.set("name", t.name);
        item.set("subsurfaceLabel", t.subsurface_label);
        out.call<void>("push", item);
    }
    return out;
}

// segments: [{endDepthM, minutes, o2, he}, ...]
// Returns {timeMin[], depthM[], n2Bar[][], heBar[][], ceilingM[], leading[]}.
val replay(const std::string& profile_id, const std::string& table_id, const val& segments,
           double interval_min, double gf) {
    const auto& profile = deco::engine_profile_by_id(profile_id);
    const deco::BuhlmannTable* table = table_id.empty() ? nullptr : &deco::table_by_id(table_id);

    std::vector<deco::ProfileSegment> parsed;
    const auto length = segments["length"].as<unsigned>();
    for (unsigned i = 0; i < length; ++i) {
        const val s = segments[i];
        parsed.push_back({s["endDepthM"].as<double>(), s["minutes"].as<double>(),
                          {s["o2"].as<double>(), s["he"].as<double>()}});
    }

    deco::TissueModel model(profile, table);
    const auto samples = deco::replay_profile(parsed, model, interval_min);

    val time = val::array(), depth = val::array(), n2 = val::array(), he = val::array(),
        ceiling = val::array(), leading = val::array();
    for (const auto& s : samples) {
        time.call<void>("push", s.time_min);
        depth.call<void>("push", s.depth_m);
        n2.call<void>("push", to_array(s.n2_bar));
        he.call<void>("push", to_array(s.he_bar));
        deco::TissueModel at(profile, table);
        at.set_state(s.n2_bar, s.he_bar);
        ceiling.call<void>("push", at.ceiling_depth_m(gf));
        leading.call<void>("push", static_cast<int>(at.leading_compartment(gf)) + 1);
    }

    val result = val::object();
    result.set("timeMin", time);
    result.set("depthM", depth);
    result.set("n2Bar", n2);
    result.set("heBar", he);
    result.set("ceilingM", ceiling);
    result.set("leading", leading);
    return result;
}

}  // namespace

EMSCRIPTEN_BINDINGS(deco_core) {
    emscripten::function("listProfiles", &list_profiles);
    emscripten::function("listTables", &list_tables);
    emscripten::function("replay", &replay);
}
