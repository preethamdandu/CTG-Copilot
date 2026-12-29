// The one-hour overview and the standard-scale view. Marks come from the Python code.
"use strict";

const TOP = 210; // edges of the heart-rate chart, in bpm
const BOTTOM = 40;
const HOUR_SECONDS = 3600;
const DECELERATIONS = ["variable", "early", "late", "prolonged"];
const SVG = "http://www.w3.org/2000/svg";
const CM = 96 / 2.54; // CSS pixels in one CSS centimetre
const BPM_PER_CM = 20;
const RATE_HEIGHT = ((TOP - BOTTOM) / BPM_PER_CM) * CM;
const UC_TOP = RATE_HEIGHT + 0.9 * CM;
const UC_HEIGHT = 2.5 * CM;
const MINUTES_PER_LABEL = { 1: 5, 2: 2, 3: 1 };

const colour = (name) => getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();
const beforeEnd = (seconds) => seconds / 60 - 60;
let shownData = null;
let endWords = "";

function countWords(marks) {
  const kinds = DECELERATIONS.map((kind) => [kind, marks.filter((mark) => mark.kind === kind).length]).filter(([, n]) => n);
  return kinds.map(([kind, n]) => `${n} ${kind}`).join(", ") || "none";
}

function drawOverview(data) {
  const { fhr, uc, baseline, uc_unusable: unusable } = data.trace;
  const first = HOUR_SECONDS - fhr.length; // seconds of the hour before the recording starts
  const x = fhr.map((_v, k) => beforeEnd(first + k));
  const contractions = uc.map((v, k) => (unusable.some((part) => first + k >= part.start && first + k < part.end) ? null : v));
  const high = fhr.map((v, k) => ({ v, x: x[k] })).filter((point) => point.v > TOP);
  const some = (kind) => data.marks.some((mark) => mark.kind === kind);
  byId("trace-note").textContent = [
    `Blue areas: decelerations found by code (${countWords(data.marks)}).`,
    some("acceleration") ? "Green bars at the top: accelerations." : "No accelerations found.",
    some("contraction") ? "Orange bars at the bottom: contractions, timing only, not strength." : "",
    "Gaps are missing signal.",
    unusable.length ? "Grey areas: the contraction signal is missing or stayed flat for 5 minutes or more, so it is not drawn." : "",
    high.length ? `▲ marks heart rate above the chart, up to ${Math.round(Math.max(...high.map((p) => p.v)))} bpm.` : "",
  ].filter(Boolean).join(" ");

  const ink = colour("ink");
  const quiet = colour("quiet");
  const axis = { gridcolor: colour("line"), zeroline: false, tickfont: { color: quiet, size: 12 }, fixedrange: true };
  const area = (part, yref, y0, y1, fillcolor, opacity) => ({
    type: "rect", xref: "x", yref, x0: beforeEnd(part.start), x1: beforeEnd(part.end), y0, y1, fillcolor, opacity, line: { width: 0 }, layer: "below",
  });
  Plotly.react(
    "trace",
    [
      { x, y: fhr, name: "Heart rate", mode: "lines", line: { color: colour("trace"), width: 1.5 }, hovertemplate: "%{y:.0f} bpm" },
      { x: baseline.map((_v, k) => beforeEnd(first + k * 15)), y: baseline, name: "Baseline", mode: "lines",
        line: { color: quiet, width: 1.5, dash: "6px,4px" }, hoverinfo: "skip" },
      { x, y: contractions, yaxis: "y2", name: "Contractions", mode: "lines", line: { color: colour("uc"), width: 1.5 }, hoverinfo: "skip" },
      { x: high.map((p) => p.x), y: high.map(() => TOP), name: "Above the chart", mode: "markers", showlegend: false, cliponaxis: false,
        marker: { symbol: "triangle-up", size: 10, color: ink }, hoverinfo: "skip" },
    ],
    {
      margin: { l: 56, r: 8, t: 28, b: 44 },
      font: { family: "system-ui, -apple-system, sans-serif", color: ink },
      paper_bgcolor: colour("surface"), plot_bgcolor: colour("surface"),
      hovermode: "x unified", hoverlabel: { bgcolor: colour("surface"), font: { color: ink } },
      legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom" },
      xaxis: { ...axis, range: [-60, 0], dtick: 10, anchor: "y2", fixedrange: false, hoverformat: ".1f",
        title: { text: endWords, font: { size: 13, color: quiet } } },
      yaxis: { ...axis, domain: [0.36, 1], range: [BOTTOM, TOP], dtick: 40, tick0: 40, title: { text: "Heart rate (bpm)", font: { size: 13, color: quiet } } },
      yaxis2: { ...axis, domain: [0, 0.28], range: [-12, 130], showticklabels: false, showgrid: false, title: { text: "Contractions", font: { size: 13, color: quiet } } },
      shapes: data.marks.map((mark) => {
        if (mark.kind === "acceleration") return area(mark, "y", TOP - 5, TOP, colour("rise"), 1);
        if (mark.kind === "contraction") return area(mark, "y2", -12, -5, colour("uc"), 1);
        return area(mark, "y", BOTTOM, TOP, colour("trace"), 0.14);
      }).concat(unusable.map((part) => area(part, "y2", -12, 130, quiet, 0.16))),
    },
    { displayModeBar: false, responsive: true, showTips: false },
  );
}

function svg(tag, attributes, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

const speed = () => Number(document.querySelector("#speed input:checked").value);

// A path that breaks where the signal is missing.
function line(values, x, y) {
  let pen = "M";
  return values.map((v, k) => {
    if (v === null) { pen = "M"; return ""; }
    const step = `${pen}${x(k).toFixed(2)} ${y(v).toFixed(2)}`;
    pen = "L";
    return step;
  }).join("");
}

// The paper view: 1, 2 or 3 cm per minute, always 20 bpm per cm.
function drawScale(data) {
  const { fhr, uc, baseline, uc_unusable: unusable } = data.trace;
  const minute = speed() * CM;
  const width = 60 * minute;
  const first = HOUR_SECONDS - fhr.length;
  const x = (seconds) => (seconds / 60) * minute;
  const y = (bpm) => ((TOP - bpm) / BPM_PER_CM) * CM;
  const ucY = (v) => UC_TOP + UC_HEIGHT * (1 - Math.min(v, 130) / 130);
  const height = UC_TOP + UC_HEIGHT + 0.9 * CM;
  const chart = svg("svg", { id: "scale-chart", width, height, role: "img",
    "aria-label": `Heart rate and contractions for one hour at ${speed()} cm per minute and 20 bpm per cm. The readings table gives the same content as text.` });
  const clip = svg("clipPath", { id: "rate-area" });
  clip.append(svg("rect", { x: 0, y: 0, width, height: RATE_HEIGHT }));
  chart.append(clip);

  for (const mark of data.marks) {
    const at = { x: x(mark.start), width: x(mark.end - mark.start), "data-kind": mark.kind };
    if (mark.kind === "contraction") chart.append(svg("rect", { ...at, y: UC_TOP + UC_HEIGHT + 3, height: 6, class: "contraction" }));
    else if (mark.kind === "acceleration") chart.append(svg("rect", { ...at, y: 0, height: 6, class: "acceleration" }));
    else chart.append(svg("rect", { ...at, y: 0, height: RATE_HEIGHT, class: "deceleration" }));
  }
  for (const part of unusable) chart.append(svg("rect", { x: x(part.start), y: UC_TOP, width: x(part.end - part.start), height: UC_HEIGHT, class: "unusable" }));

  for (let half = 1; half < 120 * speed(); half += 1) {
    if (half % (2 * speed())) chart.append(svg("line", { x1: (half * CM) / 2, x2: (half * CM) / 2, y1: 0, y2: RATE_HEIGHT, class: "fine" }));
  }
  for (let bpm = BOTTOM; bpm <= TOP; bpm += 10) {
    chart.append(svg("line", { x1: 0, x2: width, y1: y(bpm), y2: y(bpm), class: bpm % 20 ? "fine" : "twenty", "data-bpm": bpm }));
  }
  for (let k = 0; k <= 60; k += 1) {
    chart.append(svg("line", { x1: k * minute, x2: k * minute, y1: 0, y2: UC_TOP + UC_HEIGHT, class: "minute" }));
    if (k % MINUTES_PER_LABEL[speed()] === 0) {
      const anchor = k === 0 ? "start" : k === 60 ? "end" : "middle";
      chart.append(svg("text", { x: k * minute, y: height - 4, "text-anchor": anchor }, k === 60 ? "0" : `−${60 - k} min`));
    }
  }

  chart.append(svg("path", { d: line(baseline, (k) => x(first + k * 15), y), class: "base" }));
  chart.append(svg("path", { d: line(fhr, (k) => x(first + k), y), class: "rate", "clip-path": "url(#rate-area)" }));
  const drawn = uc.map((v, k) => (unusable.some((part) => first + k >= part.start && first + k < part.end) ? null : v));
  chart.append(svg("path", { d: line(drawn, (k) => x(first + k), ucY), class: "uc" }));
  for (const mark of data.marks) {
    const letter = { variable: "V", early: "E", late: "L", prolonged: "P", acceleration: "A" }[mark.kind];
    if (letter) chart.append(svg("text", { x: x((mark.start + mark.end) / 2), y: letter === "A" ? 20 : RATE_HEIGHT - 6, "text-anchor": "middle", class: "letter" }, letter));
  }
  fhr.forEach((v, k) => {
    if (v > TOP && !(fhr[k - 1] > TOP)) chart.append(svg("text", { x: x(first + k), y: 12, "text-anchor": "middle", class: "letter" }, "▲"));
  });

  const ruler = svg("svg", { width: 40, height, "aria-hidden": "true", class: "ruler" });
  for (let bpm = 60; bpm <= 200; bpm += 20) ruler.append(svg("text", { x: 34, y: y(bpm) + 4, "text-anchor": "end" }, bpm));
  ruler.append(svg("text", { x: 34, y: y(45) + 4, "text-anchor": "end" }, "bpm"));
  byId("scale-ruler").replaceChildren(ruler);
  byId("scale-scroll").replaceChildren(chart);
  byId("scale-text").textContent = `${speed()} cm/min · 20 bpm/cm`;
}

function drawTrace(data, words) {
  shownData = data;
  endWords = words;
  drawOverview(data);
  drawScale(data);
  byId("scale-scroll").scrollLeft = 0;
}

// Shade the chosen minutes and the chosen marks in both charts. null removes the shading.
function highlightTrace(state) {
  const plot = byId("trace");
  const parts = state ? [{ ...state, opacity: 0.16 }, ...state.marks.map((mark) => ({ ...mark, opacity: 0.45 }))] : [];
  const shapes = plot.layout.shapes.filter((shape) => shape.name !== "highlight");
  Plotly.relayout(plot, { shapes: [...shapes, ...parts.map((part) => ({
    name: "highlight", type: "rect", xref: "x", yref: "paper", y0: 0, y1: 1, x0: beforeEnd(part.start), x1: beforeEnd(part.end),
    fillcolor: colour("warn"), opacity: part.opacity, line: { width: 0 }, layer: "below",
  }))] });

  const chart = byId("scale-chart");
  for (const old of chart.querySelectorAll(".chosen")) old.remove();
  const minute = speed() * CM;
  parts.reverse().forEach((part) => chart.prepend(svg("rect", {
    x: (part.start / 60) * minute, width: ((part.end - part.start) / 60) * minute, y: 0, height: UC_TOP + UC_HEIGHT, class: "chosen", opacity: part.opacity,
  })));
  if (!state) return;
  const from = state.show !== undefined ? state.show : state.end - state.start === HOUR_SECONDS ? (state.marks[0] || state).start : state.start;
  byId("scale-scroll").scrollLeft = Math.max(0, (from / 60) * minute - 20);
  plot.scrollIntoView({ block: "nearest" });
}

function redraw() {
  if (!shownData) return;
  drawOverview(shownData);
  drawScale(shownData);
  highlightTrace(window.highlighted);
}

byId("speed").addEventListener("change", redraw);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redraw);
