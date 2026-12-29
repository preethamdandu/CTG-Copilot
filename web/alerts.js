// What stands out, in words. The checks and the groups are in viewer/measure.py.
"use strict";

const minutesBefore = (seconds) => Math.round((HOUR_SECONDS - seconds) / 60);

const fall = (a) => `Fall of ${lasting(a.seconds)} to ${a.lowest} bpm`;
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

const nowWords = (a) => `${a.now} bpm, low for ${lasting(a.seconds)}${a.lowest < a.now ? `, lowest ${a.lowest} bpm` : ""}`;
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
  const { now, heart, limit, signal } = data.alert_groups;
  const fact = (text, id) => { const item = el("li", text); item.id = id; return item; };
  const facts = signalFacts(data).map((row) => fact(NOT_CHECKED[row.check](row), `not-checked-${row.check}`));
  if (data.falls_in_30.length) facts.push(fact(`Falls, only counted because contractions cannot be judged throughout: ${data.falls_in_30.map(countIn30).join("; ")}.`, "falls-in-30"));
  byId("alerts").replaceChildren(
    ...alertGroup("Happening now", now.map((k) => alertLine(data, { main: k, details: [] })), "group now"),
    ...alertGroup("Heart rate and contractions", heart.map((line) => alertLine(data, line))),
    ...alertGroup("Just under a limit", limit.map((line) => alertLine(data, line)), "group", "2.5 to 3 minutes long. Check the trace."),
    ...alertGroup("Signal quality", [...signal.map((k) => alertLine(data, { main: k, details: [] })), ...facts], "group signal"),
  );
  byId("alert-times").hidden = !data.alerts.length;
  byId("no-alerts").textContent = nothingWords(data);
  byId("no-alerts").hidden = now.length + heart.length + limit.length > 0;
  byId("site-rule").hidden = !data.alerts.some((alert) => SITE_RULES.includes(alert.kind));
}
