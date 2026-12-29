// Ten recordings, one by one, then the visitor's readings beside the code's. Kept in memory only.
"use strict";

const ids = SETS.practice;
let step = 0;
let mine = ids.map(() => null);

const RANGES = { below: "outside, low", inside: "inside", above: "outside, high" };

function message(text) {
  byId("message").textContent = text;
  byId("message").hidden = !text;
}

function fillForm(answer) {
  byId("ask").reset();
  if (!answer) return;
  byId("my-baseline").value = answer.baseline;
  for (const input of document.querySelectorAll("#ask input[name]")) {
    input.checked = input.name === "variability" ? input.value === answer.variability : answer.decelerations.includes(input.value);
  }
}

async function show(focus = true) {
  const here = step;
  document.body.dataset.ready = "no";
  byId("summary").hidden = true;
  byId("reading").hidden = false;
  byId("step-title").textContent = `Recording ${step + 1} of ${ids.length}`;
  byId("next").textContent = step === ids.length - 1 ? "Compare with the code" : "Next recording";
  byId("back").hidden = step === 0;
  fillForm(mine[step]);
  try {
    const data = await recordData(ids[here]);
    if (here !== step) return;
    message("");
    byId("background-line").textContent = backgroundWords(data.background);
    drawTrace(data, data.ends, true);
    document.body.dataset.ready = "yes";
    if (focus) {
      byId("step-title").focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  } catch {
    message("This recording could not be loaded. Check the connection and try again.");
  }
}

// true or false when both sides say something, null when there is nothing to compare.
const CHECKS = [
  ["Baseline", (you, { hour }) => (!you.baseline || hour.baseline_low === null ? null : you.baseline >= hour.baseline_low - 5 && you.baseline <= hour.baseline_high + 5)],
  ["Variability", (you, { hour }) => (!RANGES[you.variability] || !hour.variability_range ? null : RANGES[you.variability] === hour.variability_range)],
  ["Any deceleration", (you, data) => (skipped(you, data) ? null : !you.decelerations.includes("none") === data.marks.some(isFall))],
  ["One over 3 minutes", (you, data) => (skipped(you, data) ? null : you.decelerations.includes("prolonged") === data.marks.some((mark) => isFall(mark) && mark.seconds > PROLONGED_SECONDS))],
];
const skipped = (you, { hour }) => !you.decelerations.length || you.decelerations.includes("cannot assess") || hour.decelerations === null;

function table(heads, rows, className) {
  const box = el("table", undefined, className);
  const head = box.createTHead().insertRow();
  for (const name of heads) {
    const cell = el(name ? "th" : "td", name);
    if (name) cell.scope = "col";
    head.append(cell);
  }
  const body = box.createTBody();
  for (const [first, ...rest] of rows) {
    const cell = el("th");
    cell.scope = "row";
    cell.append(first);
    body.insertRow().append(cell, ...rest.map((text) => el("td", text)));
  }
  return box;
}

const codeNumber = (hour, field) => (hour[field] === null ? "cannot assess" : `${levelText(hour, field)} bpm`);

function summarise() {
  const records = ids.map((id) => opened.get(id));
  const agreed = CHECKS.map(([name, check]) => {
    const results = records.map((data, k) => check(mine[k], data)).filter((result) => result !== null);
    return [name, results.length ? `${results.filter(Boolean).length} of ${results.length}` : "nothing to compare"];
  });
  byId("agreement").replaceChildren(table(["", "You and the code agree"], agreed, "answers"));
  const rows = records.map((data, k) => {
    const link = el("a", ids[k]);
    link.href = `index.html#${ids[k]}`;
    const you = mine[k];
    return [
      link, you.baseline ? `${you.baseline} bpm` : "no answer", codeNumber(data.hour, "baseline"),
      MY_VARIABILITY[you.variability] || "no answer", codeNumber(data.hour, "variability"),
      myFalls(you) || "no answer", data.hour.decelerations === null ? "cannot assess" : countWords(data.marks),
    ];
  });
  byId("answers").replaceChildren(table(["Record", "Baseline: you", "Code", "Variability: you", "Code", "Decelerations: you", "Code"], rows, "rounds"));
  byId("reading").hidden = true;
  byId("summary").hidden = false;
  byId("summary-title").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

for (const id of ["replay-open", "report-open", "copy-link"]) byId(id).hidden = true;
byId("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  if (document.body.dataset.ready !== "yes") return;
  mine[step] = readForm();
  if (step === ids.length - 1) summarise();
  else {
    step += 1;
    show();
  }
});
byId("back").addEventListener("click", () => {
  mine[step] = readForm();
  step -= 1;
  show();
});
byId("again").addEventListener("click", () => {
  step = 0;
  mine = ids.map(() => null);
  show();
});
show(false);
