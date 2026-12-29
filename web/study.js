// A clinician marks falls and contractions on 20 fixed recordings and downloads the marks. Nothing is sent.
"use strict";

const NOT_DOWNLOADED = "You have answers that are not downloaded yet.";
const FORMAT = "ctg-marks-1"; // read by scripts/compare_marks.py
const ids = SETS.study;
const TYPES = ["early", "late", "variable", "prolonged", "other"]; // the choice of the clinician, never compared with the code
const SORTS = { fall: "falls", contraction: "contractions" };
let answers = {}; // record number: { finished, falls, contractions }
let unsaved = false;
let step = 0;

const answer = () => (answers[ids[step]] ||= { finished: false, falls: [], contractions: [] });
const empty = (row) => !row.finished && !row.falls.length && !row.contractions.length;

function message(text) {
  byId("message").textContent = text;
  byId("message").hidden = !text;
}

function changed() {
  unsaved = true;
  drawAnswer();
}

function drawAnswer() {
  const row = answer();
  ownMarks = Object.entries(SORTS).flatMap(([kind, sort]) => row[sort].map(([start, end, type]) => ({ kind, start, end, type }))).sort((a, b) => a.start - b.start);
  if (shownData) {
    const place = byId("scale-scroll").scrollLeft;
    drawScale(shownData);
    drawOverview(shownData);
    byId("scale-scroll").scrollLeft = place;
    moveWindow();
  }
  byId("my-marks").replaceChildren(...ownMarks.map(({ kind, start, end, type }) => {
    const item = el("li");
    const words = `${title(kind)}, ${clock(start)} to ${clock(end)}, ${lasting(end - start)}`;
    const remove = el("button", "Remove");
    remove.type = "button";
    remove.setAttribute("aria-label", `Remove: ${words}`);
    remove.addEventListener("click", () => {
      row[SORTS[kind]] = row[SORTS[kind]].filter(([a, b]) => a !== start || b !== end);
      changed();
      byId("mark-message").textContent = `Removed: ${words}`;
      byId("scale-scroll").focus({ preventScroll: true });
    });
    item.append(el("span", words), " ");
    if (kind === "fall") {
      const pick = el("select");
      pick.setAttribute("aria-label", `Type, if you want to give one: ${words}`);
      for (const name of ["", ...TYPES]) {
        const option = el("option", name || "no type");
        option.value = name;
        pick.append(option);
      }
      pick.value = type || "";
      pick.addEventListener("change", () => {
        row.falls = row.falls.map((mark) => (mark[0] === start && mark[1] === end ? [start, end, ...(pick.value ? [pick.value] : [])] : mark));
        unsaved = true;
        byId("unsaved").textContent = NOT_DOWNLOADED;
      });
      item.append(pick, " ");
    }
    item.append(remove);
    return item;
  }));
  if (!ownMarks.length) byId("my-marks").append(el("li", "No marks yet.", "quiet"));
  byId("finished").checked = row.finished;
  const done = Object.values(answers).filter((some) => some.finished).length;
  byId("progress").textContent = `${done} of ${ids.length} finished`;
  byId("pick").replaceChildren(...ids.map((id, k) => {
    const option = el("option", `${k + 1}. ${id}${answers[id]?.finished ? " · finished" : ""}`);
    option.value = k;
    return option;
  }));
  byId("pick").value = step;
  byId("unsaved").textContent = unsaved ? NOT_DOWNLOADED : "";
}

async function show(focus = true) {
  const here = step;
  document.body.dataset.ready = "no";
  byId("step-title").textContent = `Recording ${step + 1} of ${ids.length}: ${ids[step]}`;
  byId("mark-message").textContent = "";
  byId("back").hidden = step === 0;
  byId("next").hidden = step === ids.length - 1;
  try {
    const data = await recordData(ids[here]);
    if (here !== step) return;
    message("");
    ownMarks = [];
    drawTrace(data, data.ends, true);
    byId("mark-note").textContent = "Blue areas and orange bars are your own marks. The code's marks are hidden.";
    drawAnswer();
    document.body.dataset.ready = "yes";
    if (focus) {
      byId("step-title").focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  } catch {
    message("This recording could not be loaded. Check the connection and try again.");
  }
}

onPair = ([start, end]) => {
  const kind = document.querySelector("#sort input:checked").value;
  const marks = answer()[SORTS[kind]];
  if (marks.some(([a, b]) => start < b && end > a)) {
    byId("mark-message").textContent = `Not added: it overlaps a ${kind} that you marked. Remove that one first.`;
    return;
  }
  marks.push([start, end]);
  marks.sort((a, b) => a[0] - b[0]);
  byId("mark-message").textContent = `Added: ${kind}, ${clock(start)} to ${clock(end)}, ${lasting(end - start)}`;
  changed();
};

function go(to) {
  step = to;
  show();
}

function readFile(text) {
  const data = JSON.parse(text);
  if (data.format !== FORMAT) throw new Error("format");
  const read = {};
  for (const [id, row] of Object.entries(data.recordings)) {
    if (!ids.includes(id)) throw new Error("recording");
    const marks = Object.values(SORTS).map((sort) => row[sort].map(([start, end, type]) => {
      if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end <= start || end > HOUR_SECONDS) throw new Error("mark");
      if (type !== undefined && (sort !== "falls" || !TYPES.includes(type))) throw new Error("type");
      return type === undefined ? [start, end] : [start, end, type];
    }));
    read[id] = { finished: row.finished === true, falls: marks[0], contractions: marks[1] };
  }
  return read;
}

for (const id of ["replay-open", "report-open", "copy-link", "caliper"]) byId(id).hidden = true;
byId("back").addEventListener("click", () => go(step - 1));
byId("next").addEventListener("click", () => go(step + 1));
byId("pick").addEventListener("change", (event) => go(Number(event.target.value)));
byId("finished").addEventListener("change", (event) => {
  answer().finished = event.target.checked;
  changed();
});
byId("download").addEventListener("click", () => {
  const recordings = Object.fromEntries(ids.filter((id) => answers[id] && !empty(answers[id])).map((id) => [id, answers[id]]));
  const link = el("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify({ format: FORMAT, recordings }, null, 1)], { type: "application/json" }));
  link.download = "ctg-marks.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  unsaved = false;
  drawAnswer();
  byId("unsaved").textContent = "Handed to your browser as ctg-marks.json. Check that it is in your downloads before you leave.";
});
byId("continue").addEventListener("click", () => { byId("continue").value = ""; });
byId("continue").addEventListener("change", async () => {
  const [file] = byId("continue").files;
  if (!file) return;
  try {
    const read = readFile(await file.text());
    if (unsaved && !window.confirm("Replace the answers on this page that are not downloaded yet?")) return;
    answers = read;
    unsaved = false;
    drawAnswer();
    byId("unsaved").textContent = "Your answers are back.";
  } catch {
    byId("unsaved").textContent = "This file cannot be used. Choose a file that you downloaded from this page.";
  }
});
window.addEventListener("beforeunload", (event) => { if (unsaved) event.preventDefault(); });
show(false);
