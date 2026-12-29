// The trace at the standard scale, and the one-hour overview that moves it. Marks come from the Python code.
"use strict";

const TOP = 210; // edges of the heart-rate chart, in bpm
const BOTTOM = 40;
const HOUR_SECONDS = 3600;
const BASELINE_SECONDS = 10; // one point of the baseline
const SVG = "http://www.w3.org/2000/svg";
const CM = 96 / 2.54; // CSS pixels in one CSS centimetre
const BPM_PER_CM = 20;
const PROLONGED_SECONDS = 180; // FIGO, as in viewer/measure.py
const RATE_HEIGHT = ((TOP - BOTTOM) / BPM_PER_CM) * CM;
const UC_TOP = RATE_HEIGHT + 0.9 * CM;
const UC_HEIGHT = 2.5 * CM;
const MINUTES_PER_LABEL = { 1: 5, 2: 2, 3: 1 };
const OVERVIEW = { rate: 76, uc: 26, height: 124 };

let shownData = null;
let endWords = "";
let ownMarks = []; // marks that a visitor made, on the study page
let asked = null; // the seconds that a page asks about, or null. The rest is shaded.
let bare = false; // true while the visitor reads the trace without the code's findings
window.highlighted = null;

const isFall = (mark) => mark.kind === "fall";
const isListed = (mark) => isFall(mark) || mark.kind === "shallow"; // numbered, and in the list of falls
let printed = 0; // the report is always at 1 cm per minute
const speed = () => printed || Number(document.querySelector("#speed input:checked").value);

function svg(tag, attributes, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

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

const without = (values, parts) => values.map((v, k) => (parts.some((part) => k >= part.start && k < part.end) ? null : v));

// Paper view: 1, 2 or 3 cm per minute, always 20 bpm per cm. ``label`` names a minute under the chart.
function paper(trace, marks, label, attributes) {
  const minute = speed() * CM;
  const minutes = trace.fhr.length / 60;
  const width = minutes * minute;
  const x = (seconds) => (seconds / 60) * minute;
  const y = (bpm) => ((TOP - bpm) / BPM_PER_CM) * CM;
  const ucY = (v) => UC_TOP + UC_HEIGHT * (1 - Math.max(0, Math.min(v, 130)) / 130);
  const height = UC_TOP + UC_HEIGHT + 0.9 * CM;
  const chart = svg("svg", { width, height, role: "img", class: "paper", ...attributes });
  const clip = svg("clipPath", { id: `${attributes.id}-area` });
  clip.append(svg("rect", { x: 0, y: 0, width, height: RATE_HEIGHT }));
  chart.append(clip);

  for (const mark of marks) {
    const at = { x: x(mark.start), width: x(mark.end - mark.start), "data-kind": mark.kind };
    if (mark.kind === "contraction") chart.append(svg("rect", { ...at, y: UC_TOP + UC_HEIGHT + 3, height: 6, class: mark.check ? "contraction check" : "contraction" }));
    else if (mark.kind === "acceleration") chart.append(svg("rect", { ...at, y: 0, height: 6, class: "acceleration" }));
    else chart.append(svg("rect", { ...at, y: 0, height: RATE_HEIGHT, class: `deceleration${mark.near_gap ? " near" : ""}${mark.kind === "shallow" ? " shallow" : ""}` }));
  }
  for (const part of trace.unusable) chart.append(svg("rect", { x: x(part.start), y: UC_TOP, width: x(part.end - part.start), height: UC_HEIGHT, class: "unusable" }));

  for (let half = 1; half < 2 * minutes * speed(); half += 1) {
    if (half % (2 * speed())) chart.append(svg("line", { x1: (half * CM) / 2, x2: (half * CM) / 2, y1: 0, y2: RATE_HEIGHT, class: "fine" }));
  }
  for (let bpm = BOTTOM; bpm <= TOP; bpm += 10) {
    chart.append(svg("line", { x1: 0, x2: width, y1: y(bpm), y2: y(bpm), class: bpm % 20 ? "fine" : "twenty", "data-bpm": bpm }));
  }
  for (let k = 0; k <= minutes; k += 1) {
    chart.append(svg("line", { x1: k * minute, x2: k * minute, y1: 0, y2: UC_TOP + UC_HEIGHT, class: "minute" }));
    if (k % MINUTES_PER_LABEL[speed()] === 0) {
      const anchor = k === 0 ? "start" : k === minutes ? "end" : "middle";
      chart.append(svg("text", { x: k * minute, y: height - 4, "text-anchor": anchor }, label(k)));
    }
  }

  if (trace.baseline) chart.append(svg("path", { d: line(trace.baseline, (k) => x(k * BASELINE_SECONDS), y), class: "base" }));
  chart.append(svg("path", { d: line(trace.fhr, x, y), class: "rate", "clip-path": `url(#${attributes.id}-area)` }));
  chart.append(svg("path", { d: line(without(trace.uc, trace.unusable), x, ucY), class: "uc" }));
  for (const mark of marks) {
    const middle = x((mark.start + mark.end) / 2);
    if (mark.check) chart.append(svg("text", { x: middle, y: UC_TOP + UC_HEIGHT - 4, "text-anchor": "middle", class: "letter" }, "check"));
    if (mark.kind === "acceleration") chart.append(svg("text", { x: middle, y: 20, "text-anchor": "middle", class: "letter" }, "A"));
  }
  if (!bare) {
    marks.filter(isListed).forEach((mark, k) => {
      chart.append(svg("text", { x: x((mark.start + mark.end) / 2), y: RATE_HEIGHT - 6, "text-anchor": "middle", class: "letter", "data-fall": k + 1 }, `${k + 1}${mark.near_gap ? "*" : ""}`));
    });
  }
  for (const part of trace.notSeparable) {
    chart.append(svg("text", { x: x((part.start + part.end) / 2), y: UC_TOP + 12, "text-anchor": "middle", class: "letter" }, "cannot separate contractions"));
  }
  trace.fhr.forEach((v, k) => {
    if (v > TOP && !(trace.fhr[k - 1] > TOP)) chart.append(svg("text", { x: x(k), y: 12, "text-anchor": "middle", class: "letter" }, "▲"));
  });

  const ruler = svg("svg", { width: 40, height, "aria-hidden": "true", class: "ruler" });
  for (let bpm = 60; bpm <= 200; bpm += 20) ruler.append(svg("text", { x: 34, y: y(bpm) + 4, "text-anchor": "end" }, bpm));
  ruler.append(svg("text", { x: 34, y: y(45) + 4, "text-anchor": "end" }, "bpm"));
  return [ruler, chart];
}

// What may be drawn now: the plain signal, or the signal with the findings of the code.
function hourTrace(data) {
  const { fhr, uc, baseline, uc_unusable: unusable, uc_not_separable: notSeparable } = data.trace;
  return bare ? { fhr, uc, unusable: [], notSeparable: [] } : { fhr, uc, baseline, unusable, notSeparable };
}

function shadeOutside(chart, minute, height) {
  if (!asked) return;
  for (const [start, end] of [[0, asked.start], [asked.end, HOUR_SECONDS]]) {
    if (end > start) chart.append(svg("rect", { x: (start / 60) * minute, width: ((end - start) / 60) * minute, y: 0, height, class: "outside" }));
  }
}

function drawScale(data) {
  const label = (k) => (k === 60 ? "0" : `−${60 - k} min`);
  const [ruler, chart] = paper(hourTrace(data), bare ? ownMarks : data.marks, label, {
    id: "scale-chart",
    "aria-label": `Heart rate and contractions for one hour at ${speed()} cm per minute and 20 bpm per cm.${bare ? "" : " The alerts and the readings table give the findings as text."}`,
  });
  shadeOutside(chart, speed() * CM, UC_TOP + UC_HEIGHT);
  byId("scale-ruler").replaceChildren(ruler);
  byId("scale-scroll").replaceChildren(chart);
  byId("scale-text").textContent = `${speed()} cm/min · 20 bpm/cm`;
  drawTools();
}

function overviewChart(data, width, size = OVERVIEW) {
  const trace = hourTrace(data);
  const x = (seconds) => (seconds / HOUR_SECONDS) * width;
  const y = (bpm) => ((TOP - Math.max(BOTTOM, Math.min(bpm, TOP))) / (TOP - BOTTOM)) * size.rate;
  const ucY = (v) => size.rate + 4 + size.uc * (1 - Math.max(0, Math.min(v, 130)) / 130);
  const bottom = size.rate + 4 + size.uc;
  const chart = svg("svg", { width, height: size.height, class: "small" });
  for (const mark of (bare ? ownMarks : data.marks).filter(isListed)) chart.append(svg("rect", { x: x(mark.start), width: x(mark.end - mark.start), y: 0, height: size.rate, class: mark.kind === "shallow" ? "deceleration shallow" : "deceleration" }));
  for (let k = 0; k <= 60; k += 10) {
    chart.append(svg("line", { x1: x(k * 60), x2: x(k * 60), y1: 0, y2: bottom, class: "minute" }));
    chart.append(svg("text", { x: x(k * 60), y: size.height - 4, "text-anchor": k === 0 ? "start" : k === 60 ? "end" : "middle" }, k === 60 ? "0" : `−${60 - k}`));
  }
  for (const bpm of [110, 160]) chart.append(svg("line", { x1: 0, x2: width, y1: y(bpm), y2: y(bpm), class: "minute" }));
  if (trace.baseline) chart.append(svg("path", { d: line(trace.baseline, (k) => x(k * BASELINE_SECONDS), y), class: "base" }));
  chart.append(svg("path", { d: line(trace.fhr, x, y), class: "rate" }));
  chart.append(svg("path", { d: line(without(trace.uc, trace.unusable), x, ucY), class: "uc" }));
  return chart;
}

function drawOverview(data) {
  const box = byId("overview");
  if (!box.clientWidth) return;
  const chart = overviewChart(data, box.clientWidth);
  shadeOutside(chart, box.clientWidth / 60, OVERVIEW.rate + 4 + OVERVIEW.uc);
  chart.append(svg("rect", {
    x: 0, y: 1, width: 0, height: OVERVIEW.rate + 3 + OVERVIEW.uc, class: "window", tabindex: 0, role: "slider", "aria-label": "Part of the hour in the trace above",
    "aria-valuemin": -60, "aria-valuemax": 0,
  }));
  box.replaceChildren(chart);
  moveWindow();
}

// The frame in the overview shows which part of the hour the large trace shows.
function moveWindow() {
  const scroll = byId("scale-scroll");
  const frame = document.querySelector("#overview .window");
  if (!frame || !scroll.scrollWidth) return;
  const width = byId("overview").clientWidth;
  const from = scroll.scrollLeft / scroll.scrollWidth;
  const share = Math.min(1, scroll.clientWidth / scroll.scrollWidth);
  frame.setAttribute("x", from * width + 1);
  frame.setAttribute("width", Math.max(2, share * width - 2));
  const [first, last] = [from, from + share].map((part) => Math.round(60 - 60 * part));
  frame.setAttribute("aria-valuenow", -first);
  frame.setAttribute("aria-valuetext", `${first} to ${Math.max(0, last)} minutes before the end`);
}

function centreOn(share) {
  const scroll = byId("scale-scroll");
  scroll.scrollLeft = share * scroll.scrollWidth - scroll.clientWidth / 2;
}

function countWords(marks) {
  const falls = marks.filter(isFall);
  const long = falls.filter((mark) => mark.seconds > PROLONGED_SECONDS).length;
  return falls.length ? `${falls.length}${long ? `, ${long} over 3 min` : ""}` : "none";
}

function traceNote(data) {
  const high = data.trace.fhr.reduce((top, v) => Math.max(top, v ?? 0), 0);
  const words = [`Minutes before the end of ${endWords}. Gaps are missing signal.`];
  if (high > TOP) words.push(`▲ marks heart rate above the chart, up to ${Math.round(high)} bpm.`);
  if (!bare) words.push(`Dashed line: baseline. Blue areas: decelerations (${countWords(data.marks)}), numbered as in the list of falls.`);
  if (!bare && data.marks.some((mark) => mark.kind === "shallow")) words.push("Yellow areas: shallow falls of 10 to 15 bpm, marked where variability is low and there are no accelerations.");
  if (!bare && data.marks.some((mark) => mark.near_gap)) words.push("* near missing signal, check trace.");
  return words.join(" ");
}

function markNote(data) {
  if (bare) return "Marks of the code are hidden until you answer.";
  const words = ["The numbers of the decelerations are those of the list of falls. Dashed edge and *: near missing signal. Green bars at the top, A: accelerations. Orange bars at the bottom: contractions, timing only, not strength. \"Check\": longer than 2 minutes, so it may be more than one."];
  if (data.trace.uc_unusable.length) words.push("Grey areas: the contraction signal is missing or stayed flat for 5 minutes or more.");
  return words.join(" ");
}

function drawSecondStage(data) {
  const place = byId("second");
  if (!place) return; // the practice and study pages have only the hour
  place.hidden = !data.second_stage;
  byId("second-chart").replaceChildren();
  byId("second-ruler").replaceChildren();
  if (!data.second_stage || !place.querySelector("details").open) return;
  const [ruler, chart] = paper({ ...data.second_stage, unusable: [], notSeparable: [] }, [], (k) => `${k} min`, {
    id: "second-svg", "aria-label": "Heart rate and contractions after the start of the second stage. Trace only, without readings.",
  });
  byId("second-ruler").replaceChildren(ruler);
  byId("second-chart").replaceChildren(chart);
}

function drawTrace(data, end, plain = false) {
  const same = shownData && (shownData.whole || shownData) === (data.whole || data); // a replay shows views of one hour
  shownData = data;
  endWords = end;
  bare = plain;
  window.highlighted = null;
  if (!same && byId("second")) byId("second").querySelector("details").open = false;
  byId("trace-note").textContent = traceNote(data);
  byId("mark-note").textContent = markNote(data);
  drawScale(data);
  drawOverview(data);
  drawSecondStage(data);
  if (!same) {
    clearTools();
    byId("scale-scroll").scrollLeft = 0;
  }
  moveWindow();
}

// Shade the chosen minutes and the chosen marks in both charts. null removes the shading.
function shade(state) {
  const parts = state ? [...state.marks.map((mark) => ({ ...mark, opacity: 0.45 })), { ...state, opacity: 0.2 }] : [];
  const views = [[byId("scale-chart"), speed() * CM, UC_TOP + UC_HEIGHT], [document.querySelector("#overview svg"), byId("overview").clientWidth / 60, OVERVIEW.rate + 4 + OVERVIEW.uc]];
  for (const [chart, minute, height] of views) {
    if (!chart) continue;
    for (const old of chart.querySelectorAll(".chosen")) old.remove();
    for (const part of parts) {
      chart.prepend(svg("rect", { x: (part.start / 60) * minute, width: ((part.end - part.start) / 60) * minute, y: 0, height, class: "chosen", opacity: part.opacity }));
    }
  }
}

function highlightTrace(state) {
  window.highlighted = state;
  shade(state);
  if (!state) return;
  const from = state.end - state.start === HOUR_SECONDS ? (state.marks[0] || state).start : state.start;
  byId("scale-scroll").scrollLeft = Math.max(0, (from / 60) * speed() * CM - 40);
  byId("scale-frame").scrollIntoView({ block: "nearest" });
}

// One highlight at a time, for the alerts and the readings together.
function choose(button, state, words) {
  const off = !button || button.getAttribute("aria-pressed") === "true";
  for (const other of document.querySelectorAll("#readings button, #falls button, #alerts button")) other.setAttribute("aria-pressed", String(!off && other === button));
  byId("highlight-note").textContent = off ? "Click a reading to highlight that part of the trace." : `Highlighted on the trace: ${words}.`;
  highlightTrace(off ? null : state);
}

byId("speed").addEventListener("change", () => {
  if (!shownData) return;
  const scroll = byId("scale-scroll");
  const middle = (scroll.scrollLeft + scroll.clientWidth / 2) / scroll.scrollWidth;
  drawScale(shownData);
  drawSecondStage(shownData);
  shade(window.highlighted);
  centreOn(middle);
  moveWindow();
});
byId("scale-scroll").addEventListener("scroll", moveWindow, { passive: true });
byId("second")?.querySelector("details").addEventListener("toggle", () => { if (shownData) drawSecondStage(shownData); });

const overview = byId("overview");
const pointTo = (event) => {
  const box = overview.getBoundingClientRect();
  centreOn((event.clientX - box.left) / box.width);
};
overview.addEventListener("pointerdown", (event) => {
  overview.setPointerCapture(event.pointerId);
  pointTo(event);
});
overview.addEventListener("pointermove", (event) => { if (overview.hasPointerCapture(event.pointerId)) pointTo(event); });
overview.addEventListener("keydown", (event) => {
  const scroll = byId("scale-scroll");
  const five = scroll.scrollWidth / 12;
  const to = { ArrowLeft: scroll.scrollLeft - five, ArrowRight: scroll.scrollLeft + five, Home: 0, End: scroll.scrollWidth }[event.key];
  if (to === undefined) return;
  scroll.scrollLeft = to;
  event.preventDefault();
});
let overviewWidth = 0;
new ResizeObserver(() => {
  if (!shownData || overview.clientWidth === overviewWidth) return;
  overviewWidth = overview.clientWidth;
  drawOverview(shownData);
  shade(window.highlighted);
}).observe(overview);
