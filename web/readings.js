// The readings table. All values come from the Python code in viewer/.
"use strict";

const ROWS = [
  ["baseline", "Baseline", "bpm"],
  ["variability", "Variability (estimate)", "bpm"],
  ["accelerations", "Accelerations", "", "acceleration"],
  ["decelerations", "Decelerations", "", "fall"],
  ["prolonged", "Of these over 3 minutes", "", "fall", (mark) => mark.seconds > PROLONGED_SECONDS],
  ["near_gap", "Of these near missing signal", "", "fall", (mark) => mark.near_gap],
  ["shallow", "Shallow falls (10 to 15 bpm)", "", "shallow"],
  ["contractions", "Contractions", "", "contraction"],
  ["missing", "Missing signal", "%"],
];
const span = (column) => `${column.from === 0 ? "0" : `−${-column.from}`} to ${column.to === 0 ? "0" : `−${-column.to}`}`;
const spanWords = (column) => `${-column.from} to ${-column.to} minutes before the end`;

function readingWords(column, field, unit) {
  const value = column[field];
  const range = column[`${field}_range`];
  const text = value === null ? column[`${field}_note`] || (column.waiting ? "not yet" : "cannot assess") : unit === "bpm" ? levelText(column, field) : `${value}${unit}`;
  return { value, range, text, outside: Boolean(range) && range !== "inside" };
}

function readingCell(data, row, column, position) {
  const [field, name, unit, kind, counted = () => true] = row;
  const { value, range, text, outside } = readingWords(column, field, unit);
  const button = el("button", undefined, outside ? "out" : undefined);
  button.type = "button";
  button.dataset.field = field;
  button.dataset.column = position;
  button.setAttribute("aria-pressed", "false");
  button.append(el("span", text, value === null ? "unknown" : "value"));
  if (range) button.append(" ", el("span", range, "range"));
  const starts = (mark) => mark.start >= (column.from + 60) * 60 && mark.start < (column.to + 60) * 60;
  const marks = value === null || !kind ? [] : data.marks.filter((mark) => mark.kind === kind && counted(mark) && starts(mark));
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

// Every fall with what was measured. Its type is not named.
function drawFalls(data) {
  const falls = data.marks.filter(isListed);
  const table = el("table", undefined, "falls");
  table.append(el("caption", falls.length ? "Each fall" : "No falls marked"));
  if (falls.length) {
    const head = table.createTHead().insertRow();
    for (const name of ["Fall", "Length", "Lowest, bpm", "Depth, bpm", "Lowest point and contraction's peak"]) {
      const cell = el("th", name);
      cell.scope = "col";
      head.append(cell);
    }
    const body = table.createTBody();
    falls.forEach((mark, k) => {
      const button = el("button", `${k + 1} at ${clock(mark.start)}`);
      button.type = "button";
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => choose(button, { start: mark.start, end: mark.end, marks: [] }, `fall ${k + 1}, ${fallWords(mark)}`));
      const name = el("th");
      name.scope = "row";
      name.append(button);
      if (mark.kind === "shallow") name.append(" ", el("span", "shallow fall", "near-gap"));
      const timing = el("td", timingWords(mark), mark.lag === null ? "quiet" : undefined);
      if (mark.near_gap) timing.append(" ", el("span", NEAR_GAP, "near-gap"));
      body.insertRow().append(name, el("td", lasting(mark.seconds)), el("td", mark.lowest), el("td", mark.depth), timing);
    });
  }
  byId("falls").replaceChildren(table);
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
  for (const row of ROWS.filter(([field]) => field !== "shallow" || data.hour.shallow)) { // only where such falls are marked
    const line = body.insertRow();
    const name = el("th", row[1]);
    name.scope = "row";
    if (row[2] === "bpm") name.append(" ", el("span", "bpm", "quiet"));
    line.append(name, ...columns.map((column, k) => readingCell(data, row, column, k)));
  }
  tableKeys(table);
  byId("readings").replaceChildren(table);
  drawFalls(data);
  showMore();
  choose(null);
}

byId("readings").addEventListener("scroll", showMore, { passive: true });
new ResizeObserver(showMore).observe(byId("readings"));
