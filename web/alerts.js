// The alerts above the readings, in words. The checks are in viewer/measure.py.
"use strict";

const minutesBefore = (seconds) => Math.round((HOUR_SECONDS - seconds) / 60);

function lasting(seconds) {
  const [minutes, rest] = [Math.floor(seconds / 60), Math.round(seconds % 60)];
  return minutes === 0 ? `${rest} s` : seconds >= 600 || rest === 0 ? `${Math.round(seconds / 60)} min` : `${minutes} min ${rest} s`;
}

// Longer than the limit is rounded up and shorter is rounded down, so the words and the length agree.
const nearLimit = (a) => a.seconds < 180 ? "just under 3 minutes" : "right at 3 minutes";
const OWN_CHOICE = "Display choice of this site, not a FIGO rule.";
const SOURCES = {
  repeated: "FIGO calls falls repetitive when they come with more than half of the contractions.",
  close: OWN_CHOICE, fall_near: OWN_CHOICE, fall_open: OWN_CHOICE,
};

const ALERTS = {
  slow: (a) => `Heart rate below 100 bpm for ${lasting(a.end - a.start)}`,
  fast: (a) => `Heart rate above 160 bpm for ${lasting(a.end - a.start)}`,
  fall_3: (a) => `A fall of ${lasting(a.seconds)}, over 3 minutes, down to ${a.lowest} bpm`,
  fall_5: (a) => `A fall of ${lasting(a.seconds)}, over 5 minutes, down to ${a.lowest} bpm`,
  fall_near: (a) => `A fall of ${lasting(a.seconds)}, ${nearLimit(a)}, check trace, down to ${a.lowest} bpm`,
  fall_open: (a) => `A fall of ${lasting(a.seconds)}, down to ${a.lowest} bpm`,
  close: (a) => `Falls close together, more than half of 10 minutes: ${a.count} falls, ${lasting(a.seconds)} low in total within ${lasting(a.end - a.start)}, down to ${a.lowest} bpm`,
  repeated: (a) => `Repeated falls: with ${a.count} of ${a.contractions} contractions`,
  variability_low: (a) => `Variability below 5 bpm in ${a.minutes} of the 60 minutes, over 50`,
  variability_high: (a) => `Variability above 25 bpm in ${a.minutes} of the 60 minutes, over 30`,
  variability_low_in_fall: (a) => `Variability below 5 bpm for ${lasting(a.end - a.start)} inside a fall, over 3 minutes`,
  contractions: (a) => `More than 5 contractions in 10 minutes: ${a.count} in ${lasting(a.end - a.start)}`,
  missing: (a) => `Much missing signal: no heart rate in half or more of ${a.end - a.start > 600 ? "each 10 minutes" : "these 10 minutes"}`,
};

function when(part) {
  const [from, to] = [minutesBefore(part.start), minutesBefore(part.end)];
  return from === to ? `about ${from} minutes before the end` : `${from} to ${to} minutes before the end`;
}

// "ends" is what the hour ends with: the first stage or the recording.
const stillLow = (alert, ends) => alert.unrecovered ? `, not recovered when ${alert.unrecovered === "end" ? ends : "the heart rate signal"} ${alert.unrecovered === "end" ? "ends" : "stops"}` : "";

function countIn30(part) {
  const missing = part.missing_minutes ? ` (no heart rate in ${part.missing_minutes} of the 30 minutes)` : "";
  return `${part.falls} ${part.falls === 1 ? "fall" : "falls"} ${when(part)}${missing}`;
}

const NOT_CHECKED = {
  contractions: (row) => `contractions, ${row.parts.map(when).join(" and ")}, because the signal is missing or they cannot be separated`,
  variability: (row) => `low variability for over 50 minutes, because only ${row.minutes} minutes could be measured`,
};

function drawAlerts(data) {
  byId("alerts").replaceChildren(...data.alerts.map((alert) => {
    const button = el("button");
    button.type = "button";
    button.setAttribute("aria-pressed", "false");
    const words = ALERTS[alert.kind](alert) + stillLow(alert, data.ends);
    button.append(el("strong", words), " ", el("span", when(alert)));
    if (SOURCES[alert.kind]) button.append(" ", el("small", SOURCES[alert.kind]));
    button.addEventListener("click", () => choose(button, { start: alert.start, end: alert.end, marks: [] }, `${words}, ${when(alert)}`));
    const item = el("li");
    item.append(button);
    return item;
  }));
  byId("alerts").hidden = !data.alerts.length;
  byId("no-alerts").hidden = data.alerts.length > 0;
  byId("alerts-hint").hidden = !data.alerts.length;
  byId("falls-in-30").textContent = data.falls_in_30.length ? `Contractions cannot be judged for the whole time, so the falls are only counted: ${data.falls_in_30.map(countIn30).join("; ")}.` : "";
  byId("falls-in-30").hidden = !data.falls_in_30.length;
  byId("not-checked").textContent = data.not_checked.length ? `Could not be checked: ${data.not_checked.map((row) => NOT_CHECKED[row.check](row)).join("; ")}.` : "";
  byId("not-checked").hidden = !data.not_checked.length;
}
