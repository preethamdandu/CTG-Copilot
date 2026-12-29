// The alerts above the readings, in words. The checks are in viewer/measure.py.
"use strict";

const minutesBefore = (seconds) => Math.round((HOUR_SECONDS - seconds) / 60);

function lasting(seconds) {
  const [minutes, rest] = [Math.floor(seconds / 60), Math.round(seconds % 60)];
  return minutes === 0 ? `${rest} s` : seconds >= 600 || rest === 0 ? `${Math.round(seconds / 60)} min` : `${minutes} min ${rest} s`;
}

const ALERTS = {
  slow: (a) => `Heart rate below 100 bpm for ${lasting(a.end - a.start)}`,
  fast: (a) => `Heart rate above 160 bpm for ${lasting(a.end - a.start)}`,
  fall_3: (a) => `A fall of ${lasting(a.end - a.start)}, over 3 minutes, down to ${a.lowest} bpm`,
  fall_5: (a) => `A fall of ${lasting(a.end - a.start)}, over 5 minutes, down to ${a.lowest} bpm`,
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

const NOT_CHECKED = {
  contractions: (row) => `contractions, ${row.parts.map(when).join(" and ")}, because the signal is missing or they cannot be separated`,
  variability: (row) => `low variability for over 50 minutes, because only ${row.minutes} minutes could be measured`,
};

function drawAlerts(data) {
  byId("alerts").replaceChildren(...data.alerts.map((alert) => {
    const button = el("button");
    button.type = "button";
    button.setAttribute("aria-pressed", "false");
    const words = ALERTS[alert.kind](alert);
    button.append(el("strong", words), " ", el("span", when(alert)));
    button.addEventListener("click", () => choose(button, { start: alert.start, end: alert.end, marks: [] }, `${words}, ${when(alert)}`));
    const item = el("li");
    item.append(button);
    return item;
  }));
  byId("alerts").hidden = !data.alerts.length;
  byId("no-alerts").hidden = data.alerts.length > 0;
  byId("alerts-hint").hidden = !data.alerts.length;
  byId("not-checked").textContent = data.not_checked.length ? `Could not be checked: ${data.not_checked.map((row) => NOT_CHECKED[row.check](row)).join("; ")}.` : "";
  byId("not-checked").hidden = !data.not_checked.length;
}
