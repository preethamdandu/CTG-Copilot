// One A4 page with the trace at the standard scale. It is made here from what is on the page.
"use strict";

const REPORT_MINUTES = 18; // what fits beside the scale on upright A4 at 1 cm per minute
const REPORT_OVERVIEW = { rate: 38, uc: 12, height: 70 };

function reportTrace(data, from) {
  const label = (k) => (k === 60 ? "0" : `−${60 - k} min`);
  printed = 1;
  const [ruler, chart] = paper(hourTrace(data), data.marks, label, { id: "report-chart", "aria-label": `Heart rate and contractions, −${60 - from} to −${60 - from - REPORT_MINUTES} minutes, at 1 cm per minute and 20 bpm per cm` });
  printed = 0;
  chart.style.marginLeft = `${-from * CM}px`;
  const window = el("div");
  window.id = "report-trace";
  window.append(chart);
  const strip = el("div");
  strip.id = "report-strip";
  strip.append(ruler, window);
  return strip;
}

function reportOverview(data, from) {
  const width = 19 * CM;
  const chart = overviewChart(data, width, REPORT_OVERVIEW);
  chart.setAttribute("role", "img");
  chart.setAttribute("aria-label", "The whole hour");
  chart.append(svg("rect", { x: (from / 60) * width + 1, width: (REPORT_MINUTES / 60) * width - 2, y: 1, height: REPORT_OVERVIEW.rate + 3 + REPORT_OVERVIEW.uc, class: "window" }));
  return chart;
}

function reportTable(data) {
  const columns = [...data.columns, data.hour];
  const table = el("table");
  const head = table.createTHead().insertRow();
  head.append(el("td", "Minutes before the end", "quiet"));
  columns.forEach((column, k) => {
    const cell = el("th", k === 6 ? "Full hour" : span(column));
    cell.scope = "col";
    head.append(cell);
  });
  const body = table.createTBody();
  for (const [field, name, unit] of ROWS.filter(([some]) => some !== "near_gap" && (some !== "shallow" || data.hour.shallow))) { // the * in the list of falls says it
    const line = body.insertRow();
    const cell = el("th", unit === "bpm" ? `${name} bpm` : name);
    cell.scope = "row";
    line.append(cell, ...columns.map((column) => {
      const { text, range, outside } = readingWords(column, field, unit);
      return el("td", outside ? `${text} ${range.replace("outside, ", "")}` : text.replace("cannot separate contractions", "cannot separate"), outside ? "out" : undefined);
    }));
  }
  return table;
}

// What was found on the left, what the signal did not allow on the right.
function reportAlerts(data) {
  const { first, heart, limit, signal } = data.alert_groups;
  const lines = (some) => some.flatMap((line) => [line.main, ...line.details]).map((k) => alertWords(data.alerts[k]) + (SITE_RULES.includes(data.alerts[k].kind) ? " (site rule)" : "") + (NICE_RULES.includes(data.alerts[k].kind) ? " (NICE NG229 amber limit)" : "") + (data.alerts[k].near_gap ? " *" : ""));
  const facts = [...signal.map((k) => alertWords(data.alerts[k])), ...signalFacts(data).map((row) => NOT_CHECKED[row.check](row))];
  const part = (heading, words, note = "") => {
    if (!words.length) return [];
    const list = el("ul");
    list.append(...words.map((text) => el("li", text)));
    return [el("h3", heading), ...(note ? [el("p", note, "quiet")] : []), list];
  };
  const found = el("div");
  if (!first.length && !heart.length && !limit.length) found.append(el("p", nothingWords(data)));
  found.append(...part("Heart rate and contractions", lines(heart)), ...part("Just under a limit", lines(limit)));
  const quality = el("div");
  quality.append(...part("Signal quality", facts));
  if (data.alerts.some((alert) => LOW_RULES.includes(alert.kind))) quality.append(el("p", LOW_NOTE));
  const two = el("div", undefined, "two");
  two.append(found, quality);
  const top = el("div", undefined, "report-first");
  top.append(...part("Look at first", lines(first), FIRST_NOTE)); // over the whole width, so that its lines stay short
  return first.length ? [top, two] : [two];
}

// Every fall in four columns of short text, so that the page stays one page.
function reportFalls(data) {
  const falls = data.marks.filter(isListed);
  if (!falls.length) return [];
  const list = el("ul", undefined, "report-falls");
  list.append(...falls.map((mark, k) => el("li", `${k + 1}${mark.near_gap ? "*" : ""}${mark.kind === "shallow" ? "s" : ""} ${clock(mark.start)}: ${Math.floor(mark.seconds / 60)}:${String(mark.seconds % 60).padStart(2, "0")}, ${mark.lowest} (−${mark.depth}), ${mark.lag === null ? "t?" : `${mark.lag < 0 ? "−" : "+"}${Math.abs(mark.lag)} s`}`)));
  return [list];
}

function drawReport() {
  const data = shownData;
  const from = Number(byId("report-part").value);
  const saved = Boolean(data.record_id);
  const head = el("div", undefined, "head");
  const name = el("h2", saved ? `CTG report · Record ${data.record_id}` : "CTG report · Opened recording");
  name.id = "report-title";
  head.append(name, el("p", "Research only, not for clinical use.", "warning"));
  const limits = el("p");
  limits.append(el("strong", "Limits. "), "Read by code, which can be wrong. Sinusoidal patterns are not looked for. Contractions: timing only, not strength. The mother's pulse is not in the data. Site rule: chosen for this site, not a FIGO rule. ", el("strong", NO_TYPE));
  byId("sheet").replaceChildren(
    head,
    el("p", saved ? backgroundWords(data.background) : "Background: not in the opened file."),
    el("p", `The last hour before the end of ${data.ends}. Below: ${byId("report-part").selectedOptions[0].textContent} min at 1 cm/min and 20 bpm/cm, then the whole hour.`),
    reportTrace(data, from),
    reportOverview(data, from),
    ...reportAlerts(data),
    reportTable(data),
    ...reportFalls(data),
    limits,
    el("p", `Falls: start, length in min:s, lowest rate (depth) in bpm, seconds from the contraction's peak to the lowest point, or t? where the timing is not clear. * near missing signal, check trace.${data.hour.shallow ? " s: shallow fall." : ""} A: acceleration. Dashed line: baseline. Orange bars: contractions.${saved ? " Recording: CTU-UHB database, PhysioNet, ODC-BY 1.0." : ""} CTG Copilot.`, "quiet small"),
  );
}

// The part that shows most of the first alert in the list. Without an alert, the part in view.
function firstPart(data) {
  const starts = [...byId("report-part").options].map((option) => Number(option.value));
  const [line] = [...data.alert_groups.first, ...data.alert_groups.heart, ...data.alert_groups.limit];
  if (line) {
    const alert = data.alerts[line.main];
    const shown = (start) => Math.min(alert.end, 60 * (start + REPORT_MINUTES)) - Math.max(alert.start, 60 * start);
    return starts.reduce((best, start) => (shown(start) > shown(best) ? start : best));
  }
  const scroll = byId("scale-scroll");
  const middle = ((scroll.scrollLeft + scroll.clientWidth / 2) / scroll.scrollWidth) * 60;
  return starts.reduce((best, start) => (Math.abs(start + 9 - middle) < Math.abs(best + 9 - middle) ? start : best));
}

function openReport() {
  if (!shownData) return;
  byId("report-part").value = firstPart(shownData);
  drawReport();
  byId("report").hidden = false;
  document.body.classList.add("reporting");
  byId("report-print").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

function closeReport(focus = true) {
  if (byId("report").hidden) return;
  byId("report").hidden = true;
  byId("sheet").replaceChildren();
  document.body.classList.remove("reporting");
  if (focus) byId("report-open").focus();
}

byId("report-open").addEventListener("click", openReport);
byId("report-close").addEventListener("click", () => closeReport());
byId("report-part").addEventListener("change", drawReport);
byId("report-print").addEventListener("click", () => window.print());
