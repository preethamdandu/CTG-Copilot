// The readings table. All values come from the Python code in viewer/.
"use strict";

const ROWS = [
  ["baseline", "Baseline", "bpm"],
  ["variability", "Variability (estimate)", "bpm"],
  ["accelerations", "Accelerations", "", "acceleration"],
  ["variable", "Variable decelerations", "", "variable"],
  ["early", "Early decelerations", "", "early"],
  ["late", "Late decelerations", "", "late"],
  ["prolonged", "Prolonged decelerations", "", "prolonged"],
  ["unclear", "Decelerations, type not clear", "", "unclear"],
  ["contractions", "Contractions", "", "contraction"],
  ["missing", "Missing signal", "%"],
];
const LIMITS = { baseline: [110, 160], variability: [5, 25] }; // as in viewer/hour.py
const span = (column) => `${column.from === 0 ? "0" : `−${-column.from}`} to ${column.to === 0 ? "0" : `−${-column.to}`}`;
const spanWords = (column) => `${-column.from} to ${-column.to} minutes before the end`;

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

function readingCell(data, row, column, position) {
  const [field, name, unit, kind] = row;
  const value = column[field];
  const range = column[`${field}_range`];
  const outside = Boolean(range) && range !== "inside";
  const text = value === null ? column[`${field}_note`] || (column.waiting ? "not yet" : "cannot assess") : unit === "bpm" ? levelText(column, field) : `${value}${unit}`;
  const button = el("button", undefined, outside ? "out" : undefined);
  button.type = "button";
  button.dataset.field = field;
  button.dataset.column = position;
  button.setAttribute("aria-pressed", "false");
  button.append(el("span", text, value === null ? "unknown" : "value"));
  if (range) button.append(" ", el("span", range, "range"));
  const starts = (mark) => mark.start >= (column.from + 60) * 60 && mark.start < (column.to + 60) * 60;
  const marks = value === null || !kind ? [] : data.marks.filter((mark) => mark.kind === kind && starts(mark));
  const words = `${name.toLowerCase()}, ${spanWords(column)}`;
  const said = range ? `${text} bpm, ${range.replace(/^(\w+)/, "$1 the FIGO normal range")}` : text;
  button.setAttribute("aria-label", `${title(words)}: ${said}`);
  button.addEventListener("click", () => choose(button, { start: (column.from + 60) * 60, end: (column.to + 60) * 60, marks }, words));
  const cell = el("td");
  cell.append(button);
  return cell;
}

// One tab stop for the table. Arrow keys move between readings.
function tableKeys(table) {
  const buttons = [...table.querySelectorAll("tbody tr")].map((line) => [...line.querySelectorAll("button")]);
  buttons.flat().forEach((button, k) => { button.tabIndex = k === 0 ? 0 : -1; });
  table.addEventListener("focusin", (event) => {
    if (!event.target.matches("button")) return;
    for (const button of buttons.flat()) button.tabIndex = button === event.target ? 0 : -1;
  });
  table.addEventListener("keydown", (event) => {
    if (event.key === "Escape") return choose(null);
    const step = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] }[event.key];
    const line = buttons.findIndex((some) => some.includes(document.activeElement));
    if (!step || line < 0) return undefined;
    const next = buttons[line + step[0]]?.[buttons[line].indexOf(document.activeElement) + step[1]];
    if (next) next.focus();
    event.preventDefault();
    return undefined;
  });
}

// Say that the table goes on to the right, and shade that edge until its end is reached.
function showMore() {
  const box = byId("readings");
  const hidden = box.scrollWidth - box.clientWidth;
  byId("scroll-hint").hidden = hidden < 2;
  box.parentElement.classList.toggle("more", hidden - box.scrollLeft > 2);
}

function drawReadings(data) {
  const columns = [...data.columns, data.hour];
  const table = el("table", undefined, "readings");
  table.append(el("caption"));
  table.caption.append(el("span", "Minutes before the end of the hour"));
  const head = el("tr");
  head.append(el("td"));
  columns.forEach((column, k) => {
    const cell = el("th", k === 6 ? (data.whole ? "So far" : "Full hour") : span(column));
    cell.scope = "col";
    head.append(cell);
  });
  table.createTHead().append(head);
  const body = table.createTBody();
  for (const row of ROWS) {
    const line = body.insertRow();
    const name = el("th", row[1]);
    name.scope = "row";
    if (row[2] === "bpm") name.append(" ", el("span", "bpm", "quiet"));
    line.append(name, ...columns.map((column, k) => readingCell(data, row, column, k)));
  }
  tableKeys(table);
  byId("readings").replaceChildren(table);
  showMore();
  choose(null);
}

byId("readings").addEventListener("scroll", showMore, { passive: true });
new ResizeObserver(showMore).observe(byId("readings"));
