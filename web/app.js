// Local demo of saved results. Nothing is sent anywhere.
"use strict";

const CLASSES = ["normal", "suspicious", "pathological"];
const TOP = 210; // upper edge of the heart-rate chart
const FLAT_SECONDS = 180;
const FLAT_UNITS = 2;
const byId = (id) => document.getElementById(id);
const title = (word) => word[0].toUpperCase() + word.slice(1);

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

const SHARES = ["invalid_fraction", "deceleration_share"];

// Table values: one decimal place, shares as percentages. The saved text is not changed.
function shown(value, field) {
  if (value === null) return "not measured";
  if (typeof value === "boolean") return value ? "yes" : "no";
  const share = SHARES.includes(field);
  const size = Number((Math.abs(value) * (share ? 100 : 1)).toFixed(6));
  return `${(Math.sign(value) * Math.round(size * 10)) / 10}${share ? "%" : ""}`;
}

function drawScores(row) {
  const box = byId("scores");
  box.replaceChildren();
  for (const name of CLASSES) {
    const share = (row.class_probabilities[name] * 100).toFixed(1);
    const line = el("div", undefined, name === row.category ? "score chosen" : "score");
    const track = el("span", undefined, "track");
    const bar = el("span", undefined, "bar");
    bar.style.width = `${share}%`;
    track.append(bar);
    line.append(el("span", title(name)), track, el("b", `${share}%`));
    box.append(line);
  }
  box.setAttribute("aria-label", "Model scores: " + CLASSES.map((c) => `${c} ${(row.class_probabilities[c] * 100).toFixed(1)}%`).join(", "));
}

// Stretches [start, end) in seconds where the contraction signal hardly moves.
function flatStretches(uc) {
  const found = [];
  for (let start = 0; start + FLAT_SECONDS <= uc.length; start += 1) {
    const part = uc.slice(start, start + FLAT_SECONDS);
    if (part.includes(null) || Math.max(...part) - Math.min(...part) > FLAT_UNITS) continue;
    const last = found[found.length - 1];
    if (last && start <= last[1]) last[1] = start + FLAT_SECONDS;
    else found.push([start, start + FLAT_SECONDS]);
  }
  return found;
}

function drawTrace(row) {
  const { fhr, uc, baseline, decelerations } = row.trace;
  const minutes = (seconds) => seconds / 60 - fhr.length / 60;
  const x = fhr.map((_v, k) => minutes(k));
  const kinds = {};
  for (const d of decelerations) kinds[d.kind] = (kinds[d.kind] || 0) + 1;
  const list = Object.entries(kinds).map(([kind, n]) => `${n} ${kind}`).join(", ");
  const flat = flatStretches(uc);
  const contractions = uc.map((v, k) => (flat.some(([a, b]) => k >= a && k < b) ? null : v));
  const high = fhr.map((v, k) => ({ v, x: x[k] })).filter((p) => p.v > TOP);
  byId("trace-note").textContent = [
    `The 60 minutes the model used. Blue areas: decelerations found by code (${list || "none"}). Gaps are missing signal.`,
    flat.length ? "Grey areas: the contraction signal stayed flat for 3 minutes or more, so it is probably missing and is not drawn." : "",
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
          type: "rect", xref: "x", yref: "y", x0: minutes(d.start), x1: minutes(d.end), y0: 40, y1: TOP,
          fillcolor: "#257de0", opacity: 0.12, line: { width: 0 }, layer: "below",
        })),
        ...flat.map(([start, end]) => ({
          type: "rect", xref: "x", yref: "y2", x0: minutes(start), x1: minutes(end), y0: 0, y1: 130,
          fillcolor: "#5c6166", opacity: 0.14, line: { width: 0 }, layer: "below",
        })),
      ],
    },
    { displayModeBar: false, responsive: true, showTips: false },
  );
}

function reasonTable(rows, caption) {
  const table = el("table");
  table.append(el("caption", caption));
  const head = el("tr");
  for (const name of ["Input", "Value", "Typical"]) {
    const cell = el("th", name);
    cell.scope = "col";
    head.append(cell);
  }
  table.createTHead().append(head);
  const body = table.createTBody();
  for (const r of rows) {
    const line = body.insertRow();
    const name = el("th", r.name);
    name.scope = "row";
    line.append(name, el("td", [shown(r.value, r.field), r.unit].filter(Boolean).join(" ")), el("td", shown(r.typical_value, r.field)));
  }
  return table;
}

function drawReasons(row) {
  const box = byId("reasons");
  box.replaceChildren();
  for (const [side, words] of [["towards", "Pushed towards"], ["away", "Pushed away from"]]) {
    const rows = row.reasons_from_code.filter((r) => r.direction === side);
    if (rows.length) box.append(reasonTable(rows, `${words} ${row.category}`));
  }
}

function drawWords(row) {
  const box = byId("words");
  const sources = byId("guidelines");
  box.replaceChildren();
  sources.replaceChildren();
  if (!row.explanation) {
    box.append(el("p", "The saved explanation for this record is missing or did not pass the checks, so it is not shown. The list from code still applies."));
    sources.append(el("p", "None saved for this record."));
    return;
  }
  box.append(el("p", row.explanation.summary));
  if (!row.explanation.away.length) {
    box.append(el("p", `Only the six strongest of 33 inputs are listed. None of those six pushed away from ${row.category}, but a weaker input may have.`, "note"));
  }
  const names = Object.fromEntries(row.reasons_from_code.map((r) => [r.field, r.name]));
  const list = el("dl");
  for (const item of [...row.explanation.towards, ...row.explanation.away]) {
    list.append(el("dt", names[item.field]), el("dd", item.plain_words));
  }
  const details = el("details");
  const button = el("summary", "Show details");
  details.addEventListener("toggle", () => { button.textContent = details.open ? "Hide details" : "Show details"; });
  details.append(button, list);
  box.append(details);
  for (const entry of row.guidelines) {
    const part = el("div", undefined, "guideline");
    part.append(el("strong", entry.pattern), el("p", `${entry.source}, section "${entry.section}" (${entry.id})`, "quiet"), el("p", entry.summary));
    for (const point of row.explanation.guideline_points.filter((p) => p.guideline_id === entry.id)) {
      part.append(el("p", `In this record: ${point.point}`));
    }
    sources.append(part);
  }
}

function show() {
  const row = window.DEMO.find((r) => r.record_id === location.hash.slice(1)) || window.DEMO[0];
  for (const link of byId("records").querySelectorAll("a")) {
    if (link.hash.slice(1) === row.record_id) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  byId("pick").value = row.record_id;
  byId("record-name").textContent = `Record ${row.record_id}, category from the simple model`;
  byId("category").textContent = title(row.category);
  const doubt = byId("doubt");
  doubt.className = row.doubtful ? "doubt marked" : "doubt quiet";
  doubt.textContent = row.doubtful ? `⚠ Doubtful. ${row.doubt_reasons.join(" ")}` : "Not marked doubtful by code. It can still be wrong.";
  drawScores(row);
  drawTrace(row);
  drawReasons(row);
  drawWords(row);
}

for (const row of window.DEMO) {
  const link = el("a");
  link.href = `#${row.record_id}`;
  link.append(el("span", row.record_id), el("span", title(row.category) + (row.doubtful ? " ⚠" : "")));
  const item = el("li");
  item.append(link);
  byId("records").append(item);
  const option = el("option", `${row.record_id} · ${title(row.category)}${row.doubtful ? " ⚠" : ""}`);
  option.value = row.record_id;
  byId("pick").append(option);
}
byId("pick").addEventListener("change", (event) => { location.hash = event.target.value; });
window.addEventListener("hashchange", () => { show(); window.scrollTo(0, 0); });
show();
