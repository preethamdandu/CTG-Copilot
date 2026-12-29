// The readings table. All values come from the Python code in viewer/ and ctg/.
"use strict";

const ROWS = [
  ["baseline", "Baseline", "bpm"],
  ["variability", "Variability (estimate)", "bpm"],
  ["accelerations", "Accelerations", "", "acceleration"],
  ["variable", "Variable decelerations", "", "variable"],
  ["early", "Early decelerations", "", "early"],
  ["late", "Late decelerations", "", "late"],
  ["prolonged", "Prolonged decelerations", "", "prolonged"],
  ["contractions", "Contractions", "", "contraction"],
  ["missing", "Missing signal", "%"],
];
const span = (column) => `${column.from === 0 ? "0" : `−${-column.from}`} to ${column.to === 0 ? "0" : `−${-column.to}`}`;
const spanWords = (column) => `${-column.from} to ${-column.to} minutes before the end`;

window.highlighted = null;

function setHighlight(state, words) {
  window.highlighted = state;
  for (const button of document.querySelectorAll("#readings button")) {
    const on = Boolean(state) && button.dataset.field === state.field && Number(button.dataset.column) === state.column;
    button.setAttribute("aria-pressed", String(on));
  }
  byId("highlight-note").textContent = state ? `Highlighted on the trace: ${words}.` : "Click a reading to highlight that part of the trace.";
  highlightTrace(state);
}

function readingCell(data, row, column, position) {
  const [field, name, unit, kind] = row;
  const value = column[field];
  const range = column[`${field}_range`];
  const text = value === null ? "cannot assess" : unit === "bpm" ? value.toFixed(1) : `${value}${unit}`;
  const button = el("button");
  button.type = "button";
  button.dataset.field = field;
  button.dataset.column = position;
  button.setAttribute("aria-pressed", "false");
  button.append(el("span", text, value === null ? "unknown" : "value"));
  if (range) button.append(" ", el("span", range, range === "inside" ? "range" : "range outside"));
  const marks = value === null || !kind ? [] : data.marks.filter((mark) => mark.kind === kind && mark.start >= (column.from + 60) * 60 && mark.start < (column.to + 60) * 60);
  const words = `${name.toLowerCase()}, ${spanWords(column)}`;
  const said = range ? `${text} bpm, ${range} the FIGO normal range`.replace(/, (low|high) the FIGO normal range/, " the FIGO normal range, $1") : text;
  button.setAttribute("aria-label", `${title(words)}: ${said}`);
  button.addEventListener("click", () => {
    const state = { field, column: position, start: (column.from + 60) * 60, end: (column.to + 60) * 60, marks };
    setHighlight(button.getAttribute("aria-pressed") === "true" ? null : state, words);
  });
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
    if (event.key === "Escape") return setHighlight(null);
    const step = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] }[event.key];
    const line = buttons.findIndex((some) => some.includes(document.activeElement));
    if (!step || line < 0) return undefined;
    const next = buttons[line + step[0]]?.[buttons[line].indexOf(document.activeElement) + step[1]];
    if (next) next.focus();
    event.preventDefault();
    return undefined;
  });
}

function drawReadings(data) {
  const columns = [...data.columns, data.hour];
  const table = el("table", undefined, "readings");
  table.append(el("caption", "Minutes before the end of the hour"));
  const head = el("tr");
  head.append(el("td"));
  columns.forEach((column, k) => {
    const cell = el("th", k === 6 ? "Full hour" : span(column));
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
  setHighlight(null);
}
