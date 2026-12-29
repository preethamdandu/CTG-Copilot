// The recordings page. Each recording is one small file, loaded when it is opened.
"use strict";

const CLASSES = ["normal", "suspicious", "pathological"];
const FIRST = "1417";
const opened = new Map();
let index = [];
let answered = false; // whether the visitor has answered for the open recording, kept in memory only

const SHARES = ["invalid_fraction", "deceleration_share"];

// Table values: one decimal place, shares as percentages. The saved text is not changed.
function shown(value, field) {
  if (value === null) return "not measured";
  if (typeof value === "boolean") return value ? "yes" : "no";
  const share = SHARES.includes(field);
  const size = Number((Math.abs(value) * (share ? 100 : 1)).toFixed(6));
  return `${(Math.sign(value) * Math.round(size * 10)) / 10}${share ? "%" : ""}`;
}

function drawScores(row) {
  const box = byId("scores");
  box.replaceChildren();
  for (const name of CLASSES) {
    const share = (row.class_probabilities[name] * 100).toFixed(1);
    const line = el("div", undefined, name === row.category ? "score chosen" : "score");
    const track = el("span", undefined, "track");
    const bar = el("span", undefined, "bar");
    bar.style.width = `${share}%`;
    track.append(bar);
    line.append(el("span", title(name)), track, el("b", `${share}%`));
    box.append(line);
  }
  box.setAttribute("aria-label", "Model scores: " + CLASSES.map((c) => `${c} ${(row.class_probabilities[c] * 100).toFixed(1)}%`).join(", "));
}

function reasonTable(rows, caption) {
  const table = el("table");
  table.append(el("caption", caption));
  const head = el("tr");
  for (const name of ["Input", "Value", "Typical"]) {
    const cell = el("th", name);
    cell.scope = "col";
    head.append(cell);
  }
  table.createTHead().append(head);
  const body = table.createTBody();
  for (const r of rows) {
    const line = body.insertRow();
    const name = el("th", r.name);
    name.scope = "row";
    line.append(name, el("td", [shown(r.value, r.field), r.unit].filter(Boolean).join(" ")), el("td", shown(r.typical_value, r.field)));
  }
  return table;
}

function drawReasons(row) {
  const box = byId("reasons");
  box.replaceChildren();
  for (const [side, words] of [["towards", "Pushed towards"], ["away", "Pushed away from"]]) {
    const rows = row.reasons_from_code.filter((r) => r.direction === side);
    if (rows.length) box.append(reasonTable(rows, `${words} ${row.category}`));
  }
}

function drawWords(row) {
  const box = byId("words");
  const sources = byId("guidelines");
  box.replaceChildren();
  sources.replaceChildren();
  if (!row.explanation) {
    box.append(el("p", "The saved explanation for this record is missing or did not pass the checks, so it is not shown. The list from code still applies."));
    sources.append(el("p", "None saved for this record."));
    return;
  }
  box.append(el("p", row.explanation.summary));
  if (!row.explanation.away.length) {
    box.append(el("p", `Only the six strongest of 33 inputs are listed. None of those six pushed away from ${row.category}, but a weaker input may have.`, "note"));
  }
  const names = Object.fromEntries(row.reasons_from_code.map((r) => [r.field, r.name]));
  const list = el("dl");
  for (const item of [...row.explanation.towards, ...row.explanation.away]) {
    list.append(el("dt", names[item.field]), el("dd", item.plain_words));
  }
  box.append(list);
  for (const entry of row.guidelines) {
    const part = el("div", undefined, "guideline");
    part.append(el("strong", entry.pattern), el("p", `${entry.source}, section "${entry.section}" (${entry.id})`, "quiet"), el("p", entry.summary));
    for (const point of row.explanation.guideline_points.filter((p) => p.guideline_id === entry.id)) {
      part.append(el("p", `In this record: ${point.point}`));
    }
    sources.append(part);
  }
}

// Written after the clinical review. The numbers are filled in from the readings of the code.
const EXAMPLE_NOTES = {
  1382: (data) => {
    const falls = data.marks.filter(isFall);
    const deepest = Math.min(...data.trace.fhr.filter((v) => v !== null));
    const shares = CLASSES.map((name) => Math.round(data.v7.class_probabilities[name] * 100)).sort((a, b) => b - a);
    return `This example shows how the model can fail. It gives a doubtful answer that the trace does not support: normal, by ${shares[0]}% to ${shares[1]}%. The table above counts ${falls.length} decelerations in this hour, and the rate falls to ${Math.round(deepest)} bpm. The model adds up numbers and does not look at the trace as a clinician does. Go by the trace, not by this answer.`;
  },
};

const waiting = () => byId("self").checked && !answered;

// "Read it yourself": nothing that the code found is visible before an answer.
function drawSelf(data) {
  const on = byId("self").checked;
  const hide = waiting();
  for (const part of document.querySelectorAll(".v7")) part.hidden = !data.v7 || hide;
  for (const id of ["alerts-section", "readings-section"]) byId(id).hidden = hide;
  for (const part of document.querySelectorAll(".answer")) part.hidden = hide;
  byId("readings-only").hidden = Boolean(data.v7) || hide;
  byId("ask").hidden = !hide;
  byId("compare").hidden = !on || hide;
  byId("self-note").textContent = hide ? "On: what the code found is hidden until you answer below the trace. Untick to show everything." : on ? "On: the next recording will ask you again." : "Off: everything is shown.";
}

const MY_VARIABILITY = { below: "below 5 bpm", inside: "5 to 25 bpm", above: "above 25 bpm", "cannot assess": "cannot assess" };

function readForm() {
  const picked = (name) => [...document.querySelectorAll(`#ask input[name=${name}]:checked`)].map((input) => input.value);
  return { baseline: byId("my-baseline").value, variability: picked("variability")[0], decelerations: picked("decelerations"), category: picked("category")[0] };
}

function drawCompare(data, mine) {
  const { hour, v7 } = data;
  const level = (field) => (hour[field] === null ? hour[`${field}_note`] || "cannot assess" : `${levelText(hour, field)} bpm, ${hour[`${field}_range`]} the normal range`.replace(/, (low|high|low and high) the normal range/, " the normal range, $1"));
  const rows = [
    ["Baseline", mine.baseline && `${mine.baseline} bpm`, level("baseline")],
    ["Variability", MY_VARIABILITY[mine.variability], level("variability")],
    ["Decelerations", mine.decelerations.join(", "), hour.variable === null ? "cannot assess" : countWords(data.marks)],
  ];
  if (v7) rows.push(["Overall category", mine.category && title(mine.category), `Research model (v7): ${title(v7.category)}${v7.doubtful ? " (doubtful)" : ""}`]);
  const table = el("table", undefined, "answers");
  const head = table.createTHead().insertRow();
  for (const name of ["", "You", "Code"]) {
    const cell = el(name ? "th" : "td", name);
    if (name) cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody();
  for (const [name, you, code] of rows) {
    const cell = el("th", name);
    cell.scope = "row";
    body.insertRow().append(cell, el("td", you || "no answer"), el("td", code));
  }
  byId("compare-table").replaceChildren(table);
  byId("compare-category").hidden = Boolean(v7);
  byId("compare-category").textContent = v7 ? "" : `Your overall category: ${mine.category ? title(mine.category) : "no answer"}. The code gives none for this recording, so there is nothing to compare it with.`;
}

function drawV7(data) {
  const { v7 } = data;
  if (!v7) return;
  const note = EXAMPLE_NOTES[data.record_id];
  byId("example-note").hidden = !note;
  byId("example-note").textContent = note ? note(data) : "";
  byId("category").textContent = title(v7.category);
  const doubt = byId("doubt");
  doubt.className = v7.doubtful ? "doubt marked" : "doubt quiet";
  doubt.textContent = v7.doubtful ? `⚠ Doubtful. ${v7.doubt_reasons.join(" ")}` : "Not marked doubtful by code. It can still be wrong.";
  drawScores(v7);
  drawReasons(v7);
  drawWords(v7);
}

function pairs(box, rows) {
  box.replaceChildren(...rows.flatMap(([name, value]) => [el("dt", name), el("dd", value === null ? "not recorded" : value, value === null ? "quiet" : undefined)]));
}

function drawHeader(background, outcome, ends) {
  const yes = (value) => (value === null ? "not recorded" : value ? "yes" : "no");
  const unit = (value, word) => (value === null ? null : `${value} ${word}`);
  const risks = [["diabetes", "diabetes"], ["hypertension", "hypertension"], ["preeclampsia", "pre-eclampsia"]];
  const found = risks.filter(([field]) => background[field]).map(([, name]) => name);
  const unknown = risks.some(([field]) => background[field] === null);
  byId("background-line").textContent = [
    unit(background.gestation_weeks, "weeks") || "gestation not recorded",
    background.age === null ? "age not recorded" : `mother ${background.age} years`,
    `parity ${background.parity ?? "not recorded"}`,
    `fever: ${yes(background.fever)}`,
    `meconium: ${yes(background.meconium)}`,
    `induced: ${yes(background.induced)}`,
    `other risks: ${found.join(", ") || (unknown ? "not recorded" : "none recorded")}`,
  ].join(" · ");
  byId("outcome-gap").textContent = ends === "the first stage" ? "The hour that is read also stops at the end of the first stage, and the baby was born later." : "This recording does not mark the end of the first stage.";
  pairs(byId("outcome-list"), [
    ["Cord artery pH", outcome.cord_ph === null ? null : outcome.cord_ph.toFixed(2)],
    ["Base deficit", unit(outcome.base_deficit, "mmol/L")],
    ["Apgar at 1 minute", outcome.apgar1],
    ["Apgar at 5 minutes", outcome.apgar5],
    ["Birth weight", unit(outcome.birth_weight_g, "g")],
    ["Delivery", outcome.delivery === "cesarean" ? "caesarean" : outcome.delivery],
  ]);
  byId("outcome").open = false;
}

function message(text) {
  byId("message").textContent = text;
  byId("message").hidden = !text;
  byId("reading").hidden = Boolean(text);
}

function drawFindings(data) {
  drawTrace(data, data.ends, waiting());
  drawAlerts(data);
  drawReadings(data);
}

function draw(data) {
  message("");
  endReplay();
  drawSelf(data);
  drawV7(data);
  drawFindings(data);
  drawHeader(data.background, data.outcome, data.ends);
  document.body.dataset.ready = "yes";
}

// "#1198" is a recording, "#1198@2075" also names a second of its hour.
const address = () => location.hash.slice(1).split("@");
const current = () => index.find((row) => row.record_id === address()[0]) || index.find((row) => row.record_id === FIRST);

window.openRecord = (data) => {
  opened.set(data.record_id, data);
  if (current().record_id !== data.record_id) return;
  draw(data);
  goToMoment();
};

function goToMoment() {
  const moment = Number.parseInt(address()[1], 10);
  if (!(moment >= 0) || address()[0] !== current().record_id) return;
  setCursor(moment);
  centreOn(cursorAt() / HOUR_SECONDS);
  moveWindow();
}

window.linkTo = (moment) => {
  const link = new URL("index.html", location.href);
  link.hash = `${current().record_id}@${moment}`;
  return link.href;
};

// The steps of a replay are one more small file.
const replays = new Map();
window.openReplay = ({ record_id: id, steps }) => replays.set(id, minutesOf(opened.get(id), steps));
window.replayMinute = async (minute) => {
  const id = current().record_id;
  if (!replays.has(id)) await loadScript(`replay/${id}.js`);
  return replays.get(id)[minute - 1];
};

function show() {
  const row = current();
  answered = false;
  byId("ask").reset();
  byId("ask-message").textContent = "";
  document.body.dataset.ready = "no";
  drawList();
  byId("record-name").textContent = `Record ${row.record_id}`;
  byId("which-hour").textContent = row.end_marked ? "The last hour of the first stage of labour." : "End of the first stage not marked: this is the last hour of the recording.";
  if (opened.has(row.record_id)) {
    draw(opened.get(row.record_id));
    goToMoment();
  } else {
    byId("background-line").textContent = "";
    message("Opening the recording…");
    loadScript(`records/${row.record_id}.js`).catch(() => { if (current() === row) message("This recording could not be loaded. Check the connection and try again."); });
  }
}

const FILTERS = [
  ["all", "all recordings"], ["fast", "fast baseline"], ["low_variability", "low variability"], ["prolonged", "prolonged fall"],
  ["missing", "signal loss"], ["none", "no alerts"],
];

// The list follows the filter, but not while an answer is awaited: it would give findings away.
function drawList() {
  const hide = waiting();
  const row = current();
  const name = byId("filter").value || "all";
  const rows = [...index].filter((some) => hide || name === "all" || some.filters.includes(name)).sort((a, b) => a.record_id - b.record_id);
  byId("filter-box").hidden = hide;
  byId("key").hidden = hide;
  const groups = [
    ["With a model category", rows.filter((some) => some.v7)],
    ["Readings only", rows.filter((some) => !some.v7 && some.end_marked)],
    ["End of the first stage not marked", rows.filter((some) => !some.end_marked)],
  ].filter(([, some]) => some.length);
  const place = byId("records").scrollTop;
  byId("records").replaceChildren();
  byId("pick").replaceChildren();
  if (!rows.includes(row)) {
    const option = el("option", `${row.record_id} (not in this filter)`);
    option.value = row.record_id;
    byId("pick").append(option);
  }
  for (const [heading, some] of groups) {
    const list = el("ul");
    const options = el("optgroup");
    options.label = `${heading} (${some.length})`;
    for (const { record_id: id, v7 } of some) {
      const word = v7 && !hide ? title(v7.category) + (v7.doubtful ? " ⚠" : "") : "";
      const link = el("a");
      link.href = `#${id}`;
      link.append(el("span", id), el("span", word));
      if (id === row.record_id) link.setAttribute("aria-current", "page");
      const item = el("li");
      item.append(link);
      list.append(item);
      const option = el("option", [id, word].filter(Boolean).join(" · "));
      option.value = id;
      options.append(option);
    }
    byId("records").append(el("h2", options.label), list);
    byId("pick").append(options);
  }
  byId("pick").value = row.record_id;
  byId("records").scrollTop = place;
  const link = byId("records").querySelector("[aria-current]");
  if (link) link.scrollIntoView({ block: "nearest" });
}

byId("copy-link").hidden = false;

window.setIndex = (rows) => {
  index = rows;
  byId("filter").replaceChildren(...FILTERS.map(([name, words]) => {
    const option = el("option", `${words} (${name === "all" ? rows.length : rows.filter((row) => row.filters.includes(name)).length})`);
    option.value = name;
    return option;
  }));
  show();
};

function redraw() {
  drawList();
  const data = opened.get(current().record_id);
  if (data) draw(data);
}

byId("self").checked = true; // a browser may restore an old state after a reload
byId("filter").addEventListener("change", drawList);
byId("self").addEventListener("change", () => {
  answered = false;
  redraw();
});
byId("skip-self").addEventListener("click", () => {
  byId("self").checked = false;
  redraw();
  byId("self").focus();
});
byId("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  const mine = readForm();
  if (!mine.baseline && !mine.variability && !mine.decelerations.length && !mine.category) {
    byId("ask-message").textContent = "Give at least one answer, or turn this off.";
    return;
  }
  answered = true;
  redraw();
  drawCompare(opened.get(current().record_id), mine);
  byId("compare-title").focus({ preventScroll: true });
  byId("compare").scrollIntoView({ block: "nearest" });
});
byId("show-outcome").addEventListener("click", () => {
  byId("outcome").open = true;
  byId("outcome-title").scrollIntoView({ block: "start" });
  byId("outcome").querySelector("summary").focus({ preventScroll: true });
});
byId("outcome").addEventListener("toggle", () => { byId("outcome").querySelector("summary").textContent = byId("outcome").open ? "Hide outcome" : "Show outcome"; });
// The address holds the record number, so the skip link must not change it.
document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();
  byId("main").focus();
});
byId("pick").addEventListener("change", (event) => { location.hash = event.target.value; });
window.addEventListener("hashchange", () => { show(); window.scrollTo(0, 0); });
