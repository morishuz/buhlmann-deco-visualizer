import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import "./style.css";
import { loadCore, type ReplayResult, type Segment } from "./core";

const PRESETS: Record<string, Segment[]> = {
  "Air 30 m for 20 min": [
    { endDepthM: 30, minutes: 1.5, o2: 0.21, he: 0 },
    { endDepthM: 30, minutes: 20, o2: 0.21, he: 0 },
    { endDepthM: 0, minutes: 3, o2: 0.21, he: 0 },
  ],
  "Air 40 m for 25 min, stops at 6 and 3 m": [
    { endDepthM: 40, minutes: 2, o2: 0.21, he: 0 },
    { endDepthM: 40, minutes: 25, o2: 0.21, he: 0 },
    { endDepthM: 6, minutes: 3.4, o2: 0.21, he: 0 },
    { endDepthM: 6, minutes: 5, o2: 0.21, he: 0 },
    { endDepthM: 3, minutes: 0.3, o2: 0.21, he: 0 },
    { endDepthM: 3, minutes: 15, o2: 0.21, he: 0 },
    { endDepthM: 0, minutes: 0.3, o2: 0.21, he: 0 },
  ],
  "Trimix 18/45 at 60 m, EAN50 from 21 m": [
    { endDepthM: 60, minutes: 3, o2: 0.18, he: 0.45 },
    { endDepthM: 60, minutes: 25, o2: 0.18, he: 0.45 },
    { endDepthM: 21, minutes: 4.3, o2: 0.18, he: 0.45 },
    { endDepthM: 21, minutes: 0, o2: 0.5, he: 0 },
    { endDepthM: 21, minutes: 2, o2: 0.5, he: 0 },
    { endDepthM: 0, minutes: 7, o2: 0.5, he: 0 },
  ],
};

const SAMPLE_INTERVAL_MIN = 0.25;

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

function compartmentColor(index: number): string {
  // Fast compartments warm, slow compartments cool.
  const hue = 10 + (index / 15) * 220;
  return `hsl(${hue} 70% 45%)`;
}

async function main() {
  const core = await loadCore();
  const profiles = core.listProfiles();
  const tables = core.listTables();

  const profileSelect = $<HTMLSelectElement>("profile");
  const tableSelect = $<HTMLSelectElement>("table");
  const compareSelect = $<HTMLSelectElement>("compare-profile");
  const compareBox = $<HTMLInputElement>("compare");
  const gfInput = $<HTMLInputElement>("gf");
  const presetSelect = $<HTMLSelectElement>("preset");
  const tbody = $<HTMLTableElement>("segments").tBodies[0];
  const errorBox = $<HTMLParagraphElement>("error");

  for (const p of profiles) {
    profileSelect.add(new Option(p.name, p.id));
    compareSelect.add(new Option(p.name, p.id));
  }
  profileSelect.value = "truthful";
  compareSelect.value = "subsurface";
  tableSelect.add(new Option("Profile default", ""));
  for (const t of tables) {
    const label = t.subsurfaceLabel ? `${t.name} (Subsurface: ${t.subsurfaceLabel})` : t.name;
    tableSelect.add(new Option(label, t.id));
  }
  for (const name of Object.keys(PRESETS)) presetSelect.add(new Option(name, name));

  function renderSegments(segments: Segment[]) {
    tbody.replaceChildren();
    for (const s of segments) addSegmentRow(s);
  }

  function addSegmentRow(s: Segment) {
    const row = tbody.insertRow();
    const cells: [string, number, number][] = [
      ["endDepthM", s.endDepthM, 0.5],
      ["minutes", s.minutes, 0.1],
      ["o2", Math.round(s.o2 * 1000) / 10, 1],
      ["he", Math.round(s.he * 1000) / 10, 1],
    ];
    for (const [field, value, step] of cells) {
      const input = document.createElement("input");
      input.type = "number";
      input.min = "0";
      input.step = String(step);
      input.value = String(value);
      input.dataset.field = field;
      input.addEventListener("input", update);
      row.insertCell().append(input);
    }
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "×";
    remove.title = "Remove segment";
    remove.addEventListener("click", () => {
      row.remove();
      update();
    });
    row.insertCell().append(remove);
  }

  function readSegments(): Segment[] {
    return Array.from(tbody.rows).map((row) => {
      const value = (field: string) =>
        Number((row.querySelector(`[data-field=${field}]`) as HTMLInputElement).value);
      return {
        endDepthM: value("endDepthM"),
        minutes: value("minutes"),
        o2: value("o2") / 100,
        he: value("he") / 100,
      };
    });
  }

  const depthChart = new uPlot(
    {
      width: 800,
      height: 260,
      title: "Depth and ceiling",
      cursor: { sync: { key: "deco" } },
      scales: { x: { time: false } },
      axes: [
        { label: "Minutes" },
        { label: "Depth (m)", values: (_u, ticks) => ticks.map((t) => String(Math.abs(t))) },
      ],
      series: [
        { label: "Minutes", value: (_u, v) => (v == null ? "" : v.toFixed(2)) },
        { label: "Depth", stroke: "#1f4e79", width: 2, value: (_u, v) => fmtDepth(v) },
        { label: "Ceiling", stroke: "#c0392b", width: 2, fill: "rgba(192,57,43,0.12)", value: (_u, v) => fmtDepth(v) },
        { label: "Compare ceiling", stroke: "#7f8c8d", width: 1.5, dash: [6, 4], value: (_u, v) => fmtDepth(v) },
      ],
    },
    [[], [], [], []],
    $("depth-chart"),
  );

  const tissueSeries: uPlot.Series[] = [{}];
  for (let i = 0; i < 16; i++) {
    tissueSeries.push({
      label: `C${i + 1}`,
      stroke: compartmentColor(i),
      width: 1.25,
      value: (_u, v) => (v == null ? "" : v.toFixed(3)),
    });
  }
  const tissueChart = new uPlot(
    {
      width: 800,
      height: 300,
      title: "Inert gas tissue pressure (N2 + He)",
      cursor: { sync: { key: "deco" } },
      scales: { x: { time: false } },
      axes: [{ label: "Minutes" }, { label: "bar" }],
      series: tissueSeries,
      legend: { show: false },
      hooks: { setCursor: [(u) => showReadout(u.cursor.idx ?? null)] },
    },
    [[], ...Array.from({ length: 16 }, () => [])],
    $("tissue-chart"),
  );

  let current: ReplayResult | null = null;

  function fmtDepth(v: number | null) {
    return v == null ? "" : `${Math.abs(v).toFixed(1)} m`;
  }

  function showReadout(idx: number | null) {
    const readout = $("readout");
    if (!current || idx == null || idx >= current.timeMin.length) {
      readout.textContent = "Hover over a chart to see the tissue state at that moment.";
      return;
    }
    const totals = current.n2Bar[idx].map((n2, i) => n2 + current!.heBar[idx][i]);
    const lead = current.leading[idx];
    readout.innerHTML =
      `<p><strong>${current.timeMin[idx].toFixed(2)} min</strong> at ${current.depthM[idx].toFixed(1)} m · ` +
      `ceiling ${current.ceilingM[idx].toFixed(1)} m · leading compartment C${lead}</p>` +
      `<div class="bars">${totals
        .map(
          (p, i) =>
            `<div class="bar${i + 1 === lead ? " lead" : ""}" title="C${i + 1}: ${p.toFixed(3)} bar">` +
            `<span style="height:${Math.min(100, (p / 6) * 100)}%;background:${compartmentColor(i)}"></span>` +
            `<small>C${i + 1}</small></div>`,
        )
        .join("")}</div>`;
  }

  function resize() {
    const width = Math.max(320, $("charts").clientWidth - 8);
    depthChart.setSize({ width, height: 260 });
    tissueChart.setSize({ width, height: 300 });
  }

  function update() {
    const profile = profiles.find((p) => p.id === profileSelect.value)!;
    $("profile-notes").textContent =
      `${profile.barPerMeter.toFixed(5)} bar/m · air O2 ${(profile.airO2Fraction * 100).toFixed(2)}% · ` +
      `tissues reset at ${(profile.surfaceTissueInertFraction * 100).toFixed(2)}% inert · ` +
      `default table ${profile.tableId}`;
    const gf = Math.min(Math.max(Number(gfInput.value) / 100, 0.1), 1.0);
    try {
      const segments = readSegments();
      current = core.replay(profile.id, tableSelect.value, segments, SAMPLE_INTERVAL_MIN, gf);
      const compare = compareBox.checked
        ? core.replay(compareSelect.value, tableSelect.value, segments, SAMPLE_INTERVAL_MIN, gf)
        : null;
      errorBox.hidden = true;
      depthChart.setData([
        current.timeMin,
        current.depthM.map((d) => -d),
        current.ceilingM.map((c) => -c),
        compare ? compare.ceilingM.map((c) => -c) : current.timeMin.map(() => null),
      ] as uPlot.AlignedData);
      tissueChart.setData([
        current.timeMin,
        ...Array.from({ length: 16 }, (_, i) =>
          current!.n2Bar.map((n2, k) => n2[i] + current!.heBar[k][i]),
        ),
      ] as uPlot.AlignedData);
      showReadout(current.timeMin.length - 1);
    } catch (error) {
      errorBox.hidden = false;
      errorBox.textContent = error instanceof Error ? error.message : String(error);
    }
  }

  for (const el of [profileSelect, tableSelect, compareSelect, compareBox, gfInput]) {
    el.addEventListener("input", update);
  }
  presetSelect.addEventListener("input", () => {
    renderSegments(PRESETS[presetSelect.value]);
    update();
  });
  $("add-segment").addEventListener("click", () => {
    const last = readSegments().at(-1) ?? { endDepthM: 0, minutes: 1, o2: 0.21, he: 0 };
    addSegmentRow({ ...last, minutes: 1 });
    update();
  });
  window.addEventListener("resize", resize);

  renderSegments(PRESETS[presetSelect.value]);
  resize();
  update();
}

main().catch((error) => {
  document.body.insertAdjacentHTML(
    "beforeend",
    `<p class="error">Could not start the deco core: ${String(error)}</p>`,
  );
});
