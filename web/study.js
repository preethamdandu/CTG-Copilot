// A clinician marks one 10-minute window in each of 20 recordings. Answers are saved in this browser only.
"use strict";

const FORMAT = "ctg-study-2"; // read by scripts/compare_marks.py
const STORE = "study-answers";
const WINDOW_SECONDS = 600;
const ids = SETS.study;
const places = ids.map((_, k) => String(k + 1)); // the page and the file use the place, not the record number
const TYPES = ["early", "late", "variable", "prolonged", "other"]; // the choice of the clinician, never compared with the code
const SORTS = { fall: "falls", contraction: "contractions" };
const CHOICES = {
  falls_seen: ["marked", "none", "cannot assess"],
  contractions_seen: ["marked", "none", "cannot assess"],
  variability: ["below", "inside", "above", "cannot assess"],
  impression: ["normal", "suspicious", "pathological", "cannot assess"],
};
const ABOUT = { role: ["obstetrician", "obstetrician in training", "midwife", "other"], years: ["under 5", "5 to 15", "over 15"] };
const LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // without I, O, 0 and 1

const newCode = () => [...crypto.getRandomValues(new Uint8Array(6))].map((n) => LETTERS[n % LETTERS.length]).join("");
const fresh = () => ({ format: FORMAT, reader: newCode(), role: "", years: "", recordings: {} });
const blank = () => ({ finished: false, falls: [], contractions: [], falls_seen: "", contractions_seen: "", baseline: "", variability: "", impression: "" });
let study = fresh();
let step = 0;
let canSave = true;
let unsaved = false; // only matters when the browser cannot save

const answer = () => (study.recordings[places[step]] ||= blank());
const windowStart = () => SETS.windows[step];
const finished = () => Object.values(study.recordings).filter((row) => row.finished).length;

function message(text) {
  byId("message").textContent = text;
  byId("message").hidden = !text;
}

function save() {
  try {
    localStorage.setItem(STORE, JSON.stringify(study));
  } catch {
    canSave = false;
    unsaved = true;
  }
  byId("save-note").textContent = canSave ? "Saved in this browser." : "This browser cannot save your answers. Download them before you leave.";
}

// Everything that is still open for a recording, in words.
function missing(row) {
  const open = [];
  if (!row.falls_seen) open.push("falls: mark them, or say that there are none or that you cannot assess");
  if (!row.contractions_seen) open.push("contractions: mark them, or say that there are none or that you cannot assess");
  if (row.falls_seen !== "cannot assess") {
    if (row.baseline === "") open.push("baseline");
    if (!row.variability) open.push("variability");
  }
  if (!row.impression) open.push("overall impression");
  return open;
}

function changed() {
  const row = answer();
  for (const sort of Object.values(SORTS)) {
    if (row[sort].length) row[`${sort}_seen`] = "marked";
    else if (row[`${sort}_seen`] === "marked") row[`${sort}_seen`] = "";
  }
  if (row.falls_seen === "cannot assess") Object.assign(row, { baseline: "", variability: "" });
  if (missing(row).length) row.finished = false;
  save();
  drawAnswer();
}

// ---- marks

const crosses = (marks, start, end, but) => marks.some((mark) => mark !== but && start < mark[1] && end > mark[0]);

// Why a mark cannot be there, or "".
function problem(kind, start, end, but) {
  const first = windowStart();
  if (start < first || start >= first + WINDOW_SECONDS) return `it starts outside the unshaded window, ${windowWords()}`;
  if (end <= start || end > HOUR_SECONDS) return "it needs an end after its start";
  return crosses(answer()[SORTS[kind]], start, end, but) ? `it overlaps a ${kind} that you marked` : "";
}

onPair = ([start, end]) => {
  const kind = document.querySelector("#sort input:checked").value;
  const why = problem(kind, start, end);
  if (why) {
    byId("mark-message").textContent = `Not added: ${why}.`;
    return;
  }
  const marks = answer()[SORTS[kind]];
  marks.push([start, end]);
  marks.sort((a, b) => a[0] - b[0]);
  byId("mark-message").textContent = `Added: ${kind}, ${clock(start)} to ${clock(end)}, ${lasting(end - start)}`;
  changed();
};

function move(kind, mark, edge, by) {
  const to = [mark[0] + (edge === "start" ? by : 0), mark[1] + (edge === "end" ? by : 0)];
  const why = problem(kind, ...to, mark);
  if (why) {
    byId("mark-message").textContent = `Not moved: ${why}.`;
    return;
  }
  [mark[0], mark[1]] = to;
  byId("mark-message").textContent = `${title(kind)} now ${clock(to[0])} to ${clock(to[1])}, ${lasting(to[1] - to[0])}`;
  changed();
}

function nudges(kind, mark, edge) {
  const box = el("span", undefined, "nudges");
  box.append(el("span", edge === "start" ? "Start" : "End", "quiet"));
  for (const by of [-5, -1, 1, 5]) {
    const button = el("button", `${by < 0 ? "−" : "+"}${Math.abs(by)} s`);
    button.type = "button";
    button.dataset.edge = edge;
    button.dataset.by = by;
    button.setAttribute("aria-label", `Move the ${edge} of this ${kind} ${Math.abs(by)} ${Math.abs(by) === 1 ? "second" : "seconds"} ${by < 0 ? "earlier" : "later"}`);
    button.addEventListener("click", () => move(kind, mark, edge, by));
    box.append(button);
  }
  return box;
}

function typeChoice(mark, words) {
  const pick = el("select");
  pick.setAttribute("aria-label", `Type, if you want to give one: ${words}`);
  for (const name of ["", ...TYPES]) {
    const option = el("option", name || "no type");
    option.value = name;
    pick.append(option);
  }
  pick.value = mark[2] || "";
  pick.addEventListener("change", () => {
    mark.splice(2, 1, ...(pick.value ? [pick.value] : []));
    save();
  });
  return pick;
}

function markItem(kind, mark, k) {
  const row = answer();
  const [start, end] = mark;
  const item = el("li");
  item.dataset.key = `${kind}-${k}`;
  const words = `${title(kind)}, ${clock(start)} to ${clock(end)}, ${lasting(end - start)}`;
  const remove = el("button", "Remove", "remove");
  remove.type = "button";
  remove.setAttribute("aria-label", `Remove: ${words}`);
  remove.addEventListener("click", () => {
    row[SORTS[kind]] = row[SORTS[kind]].filter((some) => some !== mark);
    byId("mark-message").textContent = `Removed: ${words}`;
    changed();
    byId("scale-scroll").focus({ preventScroll: true });
  });
  item.append(el("span", words, "words"), nudges(kind, mark, "start"), nudges(kind, mark, "end"), ...(kind === "fall" ? [typeChoice(mark, words)] : []), remove);
  return item;
}

function drawMarks(row) {
  const active = document.activeElement;
  const key = active?.closest?.("#my-marks li")?.dataset.key;
  const { edge, by } = active?.dataset || {};
  ownMarks = Object.entries(SORTS).flatMap(([kind, sort]) => row[sort].map((mark, k) => ({ kind, start: mark[0], end: mark[1], mark, k })));
  const list = ownMarks.toSorted ? ownMarks.toSorted((a, b) => a.start - b.start) : [...ownMarks].sort((a, b) => a.start - b.start);
  byId("my-marks").replaceChildren(...list.map(({ kind, mark, k }) => markItem(kind, mark, k)));
  if (!list.length) byId("my-marks").append(el("li", "No marks yet.", "quiet"));
  if (key && edge) document.querySelector(`#my-marks [data-key="${key}"] [data-edge="${edge}"][data-by="${by}"]`)?.focus({ preventScroll: true });
  if (!shownData) return;
  const place = byId("scale-scroll").scrollLeft;
  drawScale(shownData);
  drawOverview(shownData);
  byId("scale-scroll").scrollLeft = place;
  moveWindow();
}

// ---- the page

function windowWords() {
  const [from, to] = [windowStart(), windowStart() + WINDOW_SECONDS].map((second) => (HOUR_SECONDS - second) / 60);
  return `−${from} to ${to ? `−${to}` : "0"} min`;
}

function drawAnswer() {
  const row = answer();
  for (const sort of Object.values(SORTS)) byId(`${sort}-message`).textContent = "";
  drawMarks(row);
  for (const name of Object.keys(CHOICES)) for (const input of document.querySelectorAll(`#questions input[name=${name}]`)) input.checked = input.value === row[name];
  const unclear = row.baseline === "cannot assess";
  const off = row.falls_seen === "cannot assess";
  byId("window-baseline").value = unclear ? "" : row.baseline;
  byId("window-baseline").disabled = off || unclear;
  byId("baseline-unclear").checked = unclear;
  byId("baseline-unclear").disabled = off;
  for (const input of document.querySelectorAll("#questions input[name=variability]")) input.disabled = off;
  byId("progress").textContent = `${finished()} of ${ids.length} finished${finished() === ids.length ? ". Thank you. Now download your answers below." : ""}`;
  byId("pick").replaceChildren(...places.map((place, k) => {
    const option = el("option", `Recording ${place}${study.recordings[place]?.finished ? " · finished" : ""}`);
    option.value = k;
    return option;
  }));
  byId("pick").value = step;
  byId("finish").textContent = step === ids.length - 1 ? "Finish" : "Finish and go on";
  byId("reader-code").textContent = study.reader;
  for (const name of Object.keys(ABOUT)) byId(name).value = study[name];
}

async function show(focus = true) {
  const here = step;
  document.body.dataset.ready = "no";
  byId("step-title").textContent = `Recording ${step + 1} of ${ids.length}`;
  byId("window-words").textContent = `Mark in the unshaded window only: ${windowWords()} before the end. The rest of the hour is for context.`;
  byId("mark-message").textContent = "";
  byId("missing").textContent = "";
  byId("back").hidden = step === 0;
  byId("next").hidden = step === ids.length - 1;
  try {
    const data = await recordData(ids[here]);
    if (here !== step) return;
    message("");
    ownMarks = [];
    asked = { start: windowStart(), end: windowStart() + WINDOW_SECONDS };
    drawTrace(data, data.ends, true);
    byId("mark-note").textContent = "Blue areas and orange bars are your own marks. The code's marks are hidden.";
    drawAnswer();
    const scroll = byId("scale-scroll");
    if ((WINDOW_SECONDS / HOUR_SECONDS) * scroll.scrollWidth < scroll.clientWidth) centreOn((windowStart() + WINDOW_SECONDS / 2) / HOUR_SECONDS);
    else scroll.scrollLeft = (windowStart() / HOUR_SECONDS) * scroll.scrollWidth; // too wide for the screen: begin at its start
    document.body.dataset.ready = "yes";
    if (focus) {
      byId("step-title").focus({ preventScroll: true });
      byId("step-title").scrollIntoView({ block: "start" });
    }
  } catch {
    message("This recording could not be loaded. Check the connection and try again.");
  }
}

function go(to) {
  step = to;
  show();
}

// ---- files

function readMarks(row, sort) {
  return row[sort].map(([start, end, type]) => {
    if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end <= start || end > HOUR_SECONDS) throw new Error("mark");
    if (type !== undefined && (sort !== "falls" || !TYPES.includes(type))) throw new Error("type");
    return type === undefined ? [start, end] : [start, end, type];
  });
}

function readFile(text) {
  const data = JSON.parse(text);
  if (data.format === "ctg-marks-1") throw new Error("old");
  if (data.format !== FORMAT || !/^[A-HJ-NP-Z2-9]{6}$/.test(data.reader)) throw new Error("format");
  for (const [name, choices] of Object.entries(ABOUT)) if (!["", ...choices].includes(data[name])) throw new Error(name);
  const recordings = {};
  for (const [place, row] of Object.entries(data.recordings)) {
    if (!places.includes(place)) throw new Error("recording");
    const read = { ...blank(), falls: readMarks(row, "falls"), contractions: readMarks(row, "contractions") };
    for (const [name, choices] of Object.entries(CHOICES)) {
      if (!["", ...choices].includes(row[name])) throw new Error(name);
      read[name] = row[name];
    }
    if (!["", "cannot assess"].includes(row.baseline) && !(Number.isInteger(row.baseline) && row.baseline >= 40 && row.baseline <= 240)) throw new Error("baseline");
    read.baseline = row.baseline;
    read.finished = row.finished === true && !missing(read).length;
    recordings[place] = read;
  }
  return { format: FORMAT, reader: data.reader, role: data.role, years: data.years, recordings };
}

// The first recording that is not finished.
function resume() {
  const open = places.findIndex((place) => !study.recordings[place]?.finished);
  step = open < 0 ? 0 : open;
}

function restore() {
  let text = null;
  try { text = localStorage.getItem(STORE); } catch { canSave = false; }
  if (!text) return;
  try {
    study = readFile(text);
    byId("instructions").open = false;
    resume();
  } catch {
    message("The answers saved in this browser are from an older version of this page and cannot be used.");
  }
}

for (const id of ["replay-open", "report-open", "copy-link", "caliper"]) byId(id).hidden = true;
byId("back").addEventListener("click", () => go(step - 1));
byId("next").addEventListener("click", () => go(step + 1));
byId("pick").addEventListener("change", (event) => go(Number(event.target.value)));
byId("questions").addEventListener("submit", (event) => event.preventDefault());
byId("questions").addEventListener("change", ({ target }) => {
  const row = answer();
  let refusal = null;
  if (target.id === "baseline-unclear") row.baseline = target.checked ? "cannot assess" : "";
  else if (target.id === "window-baseline") {
    const value = Math.round(Number(target.value));
    row.baseline = target.value !== "" && value >= 40 && value <= 240 ? value : "";
  } else {
    const sort = Object.values(SORTS).find((some) => target.name === `${some}_seen`); // only these two depend on the marks
    if (sort && (target.value === "marked") !== row[sort].length > 0) {
      refusal = [sort, row[sort].length ? `Not changed. Remove your marks of ${sort} first.` : `You have not marked any ${sort} yet.`];
    } else row[target.name] = target.value;
  }
  byId("missing").textContent = "";
  changed();
  if (refusal) byId(`${refusal[0]}-message`).textContent = refusal[1];
});
byId("finish").addEventListener("click", () => {
  const open = missing(answer());
  byId("missing").textContent = open.length ? `Still to answer: ${open.join("; ")}.` : "";
  if (open.length) return;
  answer().finished = true;
  save();
  if (step < ids.length - 1) go(step + 1);
  else {
    drawAnswer();
    byId("file-title").scrollIntoView({ block: "center" });
    byId("download").focus({ preventScroll: true });
  }
});
for (const name of Object.keys(ABOUT)) byId(name).addEventListener("change", (event) => { study[name] = event.target.value; save(); });
byId("download").addEventListener("click", () => {
  const recordings = Object.fromEntries(Object.entries(study.recordings).filter(([, row]) => JSON.stringify(row) !== JSON.stringify(blank())));
  const link = el("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify({ ...study, recordings }, null, 1)], { type: "application/json" }));
  link.download = `ctg-study-${study.reader}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  unsaved = false;
  byId("file-note").textContent = `Handed to your browser as ${link.download}, with ${finished()} of ${ids.length} finished. Check that it is in your downloads, and return it to the person who sent you the invitation.`;
});
byId("delete").addEventListener("click", () => {
  if (!window.confirm("Delete all your answers from this browser? A file that you downloaded stays where it is.")) return;
  try { localStorage.removeItem(STORE); } catch { /* nothing was saved */ }
  study = fresh();
  unsaved = false;
  go(0);
  byId("save-note").textContent = "";
  byId("file-note").textContent = "Your answers are deleted from this browser.";
});
byId("continue").addEventListener("click", () => { byId("continue").value = ""; });
byId("continue").addEventListener("change", async () => {
  const [file] = byId("continue").files;
  if (!file) return;
  try {
    const read = readFile(await file.text());
    if (Object.keys(study.recordings).some((place) => study.recordings[place].finished) && !window.confirm("Replace the answers on this page with those in the file?")) return;
    study = read;
    save();
    resume();
    go(step);
    byId("file-note").textContent = "Your answers are back.";
  } catch (error) {
    byId("file-note").textContent = error.message === "old"
      ? "This file is from an older version of the study, which asked other questions. It cannot be used here."
      : "This file cannot be used. Choose a file that you downloaded from this page.";
  }
});
window.addEventListener("beforeunload", (event) => { if (!canSave && unsaved) event.preventDefault(); });
if (window.matchMedia("(max-width: 48rem)").matches) {
  byId("narrow").hidden = false;
  document.querySelector("#speed input[value='3']").checked = true;
}
restore();
show(false);
