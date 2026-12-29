// The code's readings as short text, for the table and the comparisons.
"use strict";

const LIMITS = { baseline: [110, 160], variability: [5, 25] }; // as in viewer/hour.py

// A whole number. If rounding would move it across a limit, it says so: 160.3 is ">160", not "160".
function whole(value, field) {
  const [low, high] = LIMITS[field];
  const number = Math.floor(value + 0.5);
  return value < low && number >= low ? `<${low}` : value > high && number <= high ? `>${high}` : String(number);
}

function levelText(column, field) {
  if (field !== "baseline" || column.baseline_low === undefined) return whole(column[field], field);
  const [low, high] = [column.baseline_low, column.baseline_high].map((value) => whole(value, field));
  return low === high ? low : `${low} to ${high}`;
}

const MY_VARIABILITY = { below: "below 5 bpm", inside: "5 to 25 bpm", above: "above 25 bpm", "cannot assess": "cannot assess" };

function codeLevel(hour, field) {
  return (hour[field] === null ? hour[`${field}_note`] || "cannot assess" : `${levelText(hour, field)} bpm, ${hour[`${field}_range`]} the normal range`.replace(/, (low|high|low and high) the normal range/, " the normal range, $1"));
}
