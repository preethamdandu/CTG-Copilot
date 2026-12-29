// What stands out, in words. The checks are in viewer/measure.py and the groups in viewer/display.py.
"use strict";

const minutesBefore = (seconds) => Math.round((HOUR_SECONDS - seconds) / 60);

// The rate came back for a moment inside a long fall, so it is not called one fall.
const withReturns = (a) => (a.returns ? ` in all, with ${a.returns} short ${a.returns === 1 ? "return" : "returns"} to the baseline` : "");
const fall = (a) => (a.returns ? `Low for ${lasting(a.seconds)}${withReturns(a)}, lowest ${a.lowest} bpm` : `Fall of ${lasting(a.seconds)} to ${a.lowest} bpm`);
const FIRST_NOTE = "This order is a choice of this site. It is not a diagnosis, and a recording without it is not shown to be normal.";
const LOW_RULES = ["variability_low", "variability_30", "variability_columns", "variability_low_in_fall"];
const LOW_NOTE = "Low variability is an estimate from the 10th to 90th percentile, so it reads lower than the full height that you see (on this site's recordings, about 60% of it). A value just under 5 may be judged normal by eye.";
const SITE_RULES = ["close", "fall_near", "fall_open", "variability_columns"];
const NICE_RULES = ["variability_30"];
const withShallow = (a) => (a.shallow ? `, with ${a.shallow} shallow ${a.shallow === 1 ? "fall" : "falls"}` : "");
const lowFor = (a) => `Variability below 5 bpm for ${a.minutes} min${withShallow(a)}`;
const ALERTS = {
  slow: (a) => `Rate below 100 bpm for ${lasting(a.end - a.start)}`,
  fast: (a) => `Rate above 160 bpm for ${lasting(a.end - a.start)}`,
  fall_3: fall,
  fall_5: fall,
  fall_near: (a) => `${fall(a)}, ${a.seconds < 180 ? "just under 3 min" : "right at 3 min"}`,
  fall_open: fall,
  close: (a) => `${a.count} close falls: ${lasting(a.seconds)}, to ${a.lowest} bpm`,
  repeated: (a) => `Falls with ${a.count} of ${a.contractions} contractions`,
  variability_low: lowFor,
  variability_30: lowFor,
  variability_columns: (a) => `Variability below 5 bpm in every 10-minute part that could be measured (${a.count} of 6)${withShallow(a)}`,
  variability_high: (a) => `Variability above 25 bpm in ${a.minutes} of 60 minutes`,
  variability_low_in_fall: (a) => `Variability below 5 bpm for ${lasting(a.end - a.start)} inside a fall`,
  contractions: (a) => `Too many contractions: ${a.count} in ${lasting(a.end - a.start)}`,
  missing: () => "Heart rate mostly missing",
};

function when(part) {
  const [from, to] = [minutesBefore(part.start), minutesBefore(part.end)];
  const label = (minutes) => (minutes ? `−${minutes}` : "0");
  return from === to ? `${label(from)} min` : `${label(from)} to ${label(to)} min`;
}

// The same minutes as on the axis of the trace.
// "Not recovered at the end" already says when.
const place = (alert) => alert.unrecovered === "end" ? (shownData.whole ? "not recovered yet" : "not recovered at the end") : `${alert.unrecovered ? "not recovered when the signal stops, " : ""}${when(alert)}`;

const NOT_CHECKED = {
  contractions: (row) => `Contractions could not be judged ${row.parts.map(when).join(" and ")}: signal missing, or they cannot be separated.`,
  variability: (row) => `Variability could not be judged ${row.parts.map(when).join(" and ")}: too little signal outside falls and accelerations.`,
  rate: (row) => `Heart rate could not be judged ${row.parts.map(when).join(" and ")}: half or more is missing.`,
};

function countIn30(part) {
  const missing = part.missing_minutes ? ` (no heart rate in ${part.missing_minutes} of the 30 minutes)` : "";
  return `${part.falls} ${part.falls === 1 ? "fall" : "falls"} ${when(part)}${missing}`;
}

const nowWords = (a) => `${a.now} bpm, low for ${lasting(a.seconds)}${withReturns(a)}${a.lowest < a.now ? `, lowest ${a.lowest} bpm` : ""}`;
const alertWords = (alert) => (alert.now === undefined ? `${ALERTS[alert.kind](alert)}, ${place(alert)}` : `Happening now: ${nowWords(alert)}`);

function alertButton(alert, position) {
  const button = el("button");
  button.type = "button";
  button.dataset.alert = position;
  button.setAttribute("aria-pressed", "false");
  const words = alertWords(alert);
  button.append(el("span", alert.now === undefined ? words : nowWords(alert), "what")); // its heading says "Happening now"
  if (SITE_RULES.includes(alert.kind)) button.append(" ", el("span", "site rule", "tag"));
  if (NICE_RULES.includes(alert.kind)) button.append(" ", el("span", "NICE NG229 amber limit", "tag"));
  if (alert.near_gap) button.append(" ", el("span", NEAR_GAP, "near-gap"));
  button.addEventListener("click", () => choose(button, { start: alert.start, end: alert.end, marks: [] }, words));
  return button;
}

function alertLine(data, line) {
  const item = el("li");
  item.append(alertButton(data.alerts[line.main], line.main));
  if (line.details.length) {
    const more = el("details");
    more.append(el("summary", `${line.details.length} more ${line.details.length === 1 ? "detail" : "details"}`));
    const list = el("ul");
    for (const k of line.details) {
      const part = el("li");
      part.append(alertButton(data.alerts[k], k));
      list.append(part);
    }
    more.append(list);
    item.append(more);
  }
  return item;
}

function alertGroup(heading, items, className = "group", note = "") {
  const box = el("div", undefined, className);
  const list = el("ul");
  list.append(...items);
  const head = el("h3", heading);
  box.append(head, ...(note ? [el("p", note, "quiet")] : []), list);
  return items.length ? [box] : [];
}

// Missing heart rate is an alert of its own, so the same minutes are not named again.
function signalFacts(data) {
  const rate = JSON.stringify(data.not_checked.find((row) => row.check === "rate")?.parts);
  return data.not_checked.filter((row) => row.check !== "rate" && (row.check !== "variability" || JSON.stringify(row.parts) !== rate));
}

// Everything in the hour that no check could see, as short names with their minutes.
const UNSEEN = { rate: "heart rate", variability: "variability", contractions: "contractions and repeated falls" };
function unseenParts(data) {
  const parts = data.not_checked.map((row) => `${UNSEEN[row.check]} ${row.parts.map(when).join(" and ")}`);
  const hidden = data.columns.filter((column) => column.baseline_note).map((column) => when({ start: 60 * (column.from + 60), end: 60 * (column.to + 60) }));
  if (hidden.length) parts.push(`baseline ${hidden.join(" and ")}`);
  const seen = data.whole ? replay.minute : 60;
  const minutes = (data.hour.missing / 100) * seen;
  if (minutes >= 1) parts.push(`${Math.round(minutes)} ${Math.round(minutes) === 1 ? "minute" : "minutes"} without heart rate in all`);
  return parts;
}

function nothingWords(data) {
  const parts = unseenParts(data);
  const far = data.whole ? " so far" : "";
  const found = parts.length ? `None met${far} in the parts that could be checked. Not checked: ${parts.join("; ")}.` : `None of these checks was met${far}.`;
  return `${found} This does not mean the trace is normal.`;
}

function drawAlerts(data) {
  const { now, first, heart, limit, signal } = data.alert_groups;
  const fact = (text, id) => { const item = el("li", text); item.id = id; return item; };
  const facts = signalFacts(data).map((row) => fact(NOT_CHECKED[row.check](row), `not-checked-${row.check}`));
  if (data.falls_in_30.length) facts.push(fact(`Falls, only counted because contractions cannot be judged throughout: ${data.falls_in_30.map(countIn30).join("; ")}.`, "falls-in-30"));
  byId("alerts").replaceChildren(
    ...alertGroup("Happening now", now.map((k) => alertLine(data, { main: k, details: [] })), "group now"),
    ...alertGroup("Look at first", first.map((line) => alertLine(data, line)), "group first", FIRST_NOTE),
    ...alertGroup("Heart rate and contractions", heart.map((line) => alertLine(data, line))),
    ...alertGroup("Just under a limit", limit.map((line) => alertLine(data, line)), "group", "2.5 to 3 minutes long. Check the trace."),
    ...alertGroup("Signal quality", [...signal.map((k) => alertLine(data, { main: k, details: [] })), ...facts], "group signal"),
  );
  const low = [...document.querySelectorAll("#alerts [data-alert]")].find((button) => LOW_RULES.includes(data.alerts[button.dataset.alert].kind));
  low?.after(el("p", LOW_NOTE, "quiet low-note")); // once, beside the first of them
  byId("alert-times").hidden = !data.alerts.length;
  byId("no-alerts").textContent = nothingWords(data);
  byId("no-alerts").hidden = now.length + first.length + heart.length + limit.length > 0;
  byId("site-rule").hidden = !data.alerts.some((alert) => SITE_RULES.includes(alert.kind));
}
