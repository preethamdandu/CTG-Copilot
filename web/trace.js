// The one-hour overview.
"use strict";

const TOP = 210; // upper edge of the heart-rate chart
const DECELERATIONS = ["variable", "early", "late", "prolonged"];

function drawTrace(row) {
  const { fhr, uc, baseline, uc_unusable } = row.trace;
  const decelerations = row.marks.filter((mark) => DECELERATIONS.includes(mark.kind));
  const inHour = (seconds) => seconds / 60 - 60;
  const minutes = (seconds) => seconds / 60 - fhr.length / 60;
  const x = fhr.map((_v, k) => minutes(k));
  const kinds = {};
  for (const d of decelerations) kinds[d.kind] = (kinds[d.kind] || 0) + 1;
  const list = Object.entries(kinds).map(([kind, n]) => `${n} ${kind}`).join(", ");
  const missingStart = 3600 - fhr.length; // seconds of the hour before the recording starts
  const flat = uc_unusable.map((part) => [part.start, part.end]);
  const contractions = uc.map((v, k) => (flat.some(([a, b]) => k + missingStart >= a && k + missingStart < b) ? null : v));
  const high = fhr.map((v, k) => ({ v, x: x[k] })).filter((p) => p.v > TOP);
  byId("trace-note").textContent = [
    `Blue areas: decelerations found by code (${list || "none"}). Gaps are missing signal.`,
    flat.length ? "Grey areas: the contraction signal is missing or stayed flat for 5 minutes or more, so it is not drawn." : "",
    high.length ? `▲ marks heart rate above the chart, up to ${Math.round(Math.max(...high.map((p) => p.v)))} bpm.` : "",
  ].filter(Boolean).join(" ");

  const ink = "#5c6166";
  const axis = { gridcolor: "#e6e9ec", zeroline: false, tickfont: { color: ink, size: 12 }, fixedrange: true };
  Plotly.react(
    "trace",
    [
      { x, y: fhr, name: "Heart rate", mode: "lines", line: { color: "#257de0", width: 1.5 }, hovertemplate: "%{y:.0f} bpm" },
      { x: baseline.map((_v, k) => minutes(k * 15)), y: baseline, name: "Baseline", mode: "lines",
        line: { color: ink, width: 1.5, dash: "6px,4px" }, hoverinfo: "skip" },
      { x, y: contractions, yaxis: "y2", name: "Contractions", mode: "lines", line: { color: "#f47230", width: 1.5 }, hovertemplate: "%{y:.0f}" },
      { x: high.map((p) => p.x), y: high.map(() => TOP), name: "Above the chart", mode: "markers", showlegend: false, cliponaxis: false,
        marker: { symbol: "triangle-up", size: 10, color: "#191919" }, hoverinfo: "skip" },
    ],
    {
      margin: { l: 56, r: 8, t: 28, b: 44 },
      font: { family: "system-ui, -apple-system, sans-serif", color: "#191919" },
      paper_bgcolor: "#fff", plot_bgcolor: "#fff",
      hovermode: "x unified", hoversubplots: "axis",
      legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom" },
      xaxis: { ...axis, range: [-60, 0], dtick: 10, anchor: "y2", fixedrange: false, hoverformat: ".1f",
        title: { text: "Minutes before the end of the first stage", font: { size: 13, color: ink } } },
      yaxis: { ...axis, domain: [0.36, 1], range: [40, TOP], dtick: 40, tick0: 40, title: { text: "Heart rate (bpm)", font: { size: 13, color: ink } } },
      yaxis2: { ...axis, domain: [0, 0.28], range: [0, 130], dtick: 50, title: { text: "Contractions", font: { size: 13, color: ink } } },
      shapes: [
        ...decelerations.map((d) => ({
          type: "rect", xref: "x", yref: "y", x0: inHour(d.start), x1: inHour(d.end), y0: 40, y1: TOP,
          fillcolor: "#257de0", opacity: 0.12, line: { width: 0 }, layer: "below",
        })),
        ...flat.map(([start, end]) => ({
          type: "rect", xref: "x", yref: "y2", x0: inHour(start), x1: inHour(end), y0: 0, y1: 130,
          fillcolor: "#5c6166", opacity: 0.14, line: { width: 0 }, layer: "below",
        })),
      ],
    },
    { displayModeBar: false, responsive: true, showTips: false },
  );
}

// Draw a frame around the chosen minutes and fill the chosen marks. null removes both.
function highlightTrace(state) {
  const plot = byId("trace");
  const kept = plot.layout.shapes.filter((shape) => shape.name !== "highlight");
  const box = (part, style) => ({
    name: "highlight", type: "rect", xref: "x", yref: "paper", y0: 0, y1: 1, x0: part.start / 60 - 60, x1: part.end / 60 - 60, ...style,
  });
  const added = state ? [
    box(state, { fillcolor: "#fbb315", opacity: 0.16, line: { width: 0 }, layer: "below" }),
    ...state.marks.map((mark) => box(mark, { fillcolor: "#fbb315", opacity: 0.45, line: { width: 0 }, layer: "below" })),
  ] : [];
  Plotly.relayout(plot, { shapes: [...kept, ...added] });
  if (state) plot.scrollIntoView({ block: "nearest", behavior: "smooth" });
}
