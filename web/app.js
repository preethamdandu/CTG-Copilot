// The recordings page. Each recording is one small file, loaded when it is opened.
"use strict";

const CLASSES = ["normal", "suspicious", "pathological"];
const opened = new Map();
let index = [];
let choice = null; // the visitor's own reading of the open recording, kept in memory only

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
  const details = el("details");
  const button = el("summary", "Show details");
  details.addEventListener("toggle", () => { button.textContent = details.open ? "Hide details" : "Show details"; });
  details.append(button, list);
  box.append(details);
  for (const entry of row.guidelines) {
    const part = el("div", undefined, "guideline");
    part.append(el("strong", entry.pattern), el("p", `${entry.source}, section "${entry.section}" (${entry.id})`, "quiet"), el("p", entry.summary));
    for (const point of row.explanation.guideline_points.filter((p) => p.guideline_id === entry.id)) {
      part.append(el("p", `In this record: ${point.point}`));
    }
    sources.append(part);
  }
}

// "Read it yourself": nothing that answers the question is visible before a choice.
function drawSelf(v7) {
  const on = byId("self").checked;
  const waiting = on && choice === null;
  for (const part of document.querySelectorAll(".v7")) part.hidden = !v7 || waiting;
  for (const part of document.querySelectorAll(".answer")) part.hidden = waiting;
  byId("readings-only").hidden = Boolean(v7) || waiting;
  byId("ask").hidden = !waiting;
  byId("key").hidden = on;
  byId("compare").hidden = !on || waiting;
  if (choice === null) return;
  byId("your-choice").textContent = title(choice);
  byId("model-choice").textContent = v7 ? title(v7.category) + (v7.doubtful ? " (doubtful)" : "") : "No category: readings only";
}

function drawV7(v7) {
  if (!v7) return;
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

function drawHeader(background, outcome) {
  const yes = (value) => (value === null ? null : value ? "yes" : "no");
  const unit = (value, word) => (value === null ? null : `${value} ${word}`);
  pairs(byId("background-list"), [
    ["Gestation", unit(background.gestation_weeks, "weeks")],
    ["Mother's age", unit(background.age, "years")],
    ["Parity", background.parity],
    ["Diabetes", yes(background.diabetes)],
    ["Hypertension", yes(background.hypertension)],
    ["Pre-eclampsia", yes(background.preeclampsia)],
    ["Fever", yes(background.fever)],
    ["Meconium", yes(background.meconium)],
    ["Labour induced", yes(background.induced)],
  ]);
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
  document.querySelector(".self").hidden = Boolean(text);
}

function draw(data) {
  message("");
  drawV7(data.v7);
  drawSelf(data.v7);
  drawTrace(data, "Minutes before the end of the first stage");
  drawReadings(data);
  drawHeader(data.background, data.outcome);
  document.body.dataset.ready = "yes";
}

const current = () => index.find((row) => row.record_id === location.hash.slice(1)) || index[0];

window.openRecord = (data) => {
  opened.set(data.record_id, data);
  if (current().record_id === data.record_id) draw(data);
};

function show() {
  const row = current();
  choice = null;
  document.body.dataset.ready = "no";
  for (const link of byId("records").querySelectorAll("a")) {
    if (link.hash.slice(1) === row.record_id) {
      link.setAttribute("aria-current", "page");
      link.scrollIntoView({ block: "nearest" });
    } else link.removeAttribute("aria-current");
  }
  byId("pick").value = row.record_id;
  byId("record-name").textContent = `Record ${row.record_id}`;
  if (row.problem) {
    message(`This recording could not be processed. ${row.problem}`);
    document.body.dataset.ready = "yes";
  } else if (opened.has(row.record_id)) {
    draw(opened.get(row.record_id));
  } else {
    message("Opening the recording…");
    const file = el("script");
    file.src = `records/${row.record_id}.js`;
    file.addEventListener("error", () => { if (current() === row) message("This recording could not be loaded. Check the connection and try again."); });
    file.addEventListener("load", () => file.remove());
    document.head.append(file);
  }
}

function drawList() {
  // The examples are ordered by category, so the order would give it away.
  const examples = index.filter((row) => row.v7);
  if (byId("self").checked) examples.sort((a, b) => a.record_id - b.record_id);
  const groups = [
    ["With a v7 category", examples],
    ["Readings only", index.filter((row) => !row.v7 && !row.problem)],
    ["Could not be processed", index.filter((row) => row.problem)],
  ];
  const place = byId("records").scrollTop;
  byId("records").replaceChildren();
  byId("pick").replaceChildren();
  for (const [name, rows] of groups) {
    const heading = `${name} (${rows.length})`;
    const list = el("ul");
    const options = el("optgroup");
    options.label = heading;
    for (const row of rows) {
      const word = row.v7 && !byId("self").checked ? title(row.v7.category) + (row.v7.doubtful ? " ⚠" : "") : "";
      const link = el("a");
      link.href = `#${row.record_id}`;
      link.append(el("span", row.record_id), el("span", word));
      const item = el("li");
      item.append(link);
      list.append(item);
      const option = el("option", [row.record_id, word].filter(Boolean).join(" · "));
      option.value = row.record_id;
      options.append(option);
    }
    byId("records").append(el("h2", heading), list);
    byId("pick").append(options);
  }
  byId("records").scrollTop = place;
}

window.setIndex = (rows) => {
  index = rows;
  drawList();
  show();
};

byId("self").addEventListener("change", () => {
  drawList();
  show();
});
byId("choices").addEventListener("click", (event) => {
  if (!event.target.value) return;
  choice = event.target.value;
  drawSelf(opened.get(current().record_id).v7);
});
byId("outcome").addEventListener("toggle", () => { byId("outcome").querySelector("summary").textContent = byId("outcome").open ? "Hide outcome" : "Show outcome"; });
// The address holds the record number, so the skip link must not change it.
document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();
  byId("main").focus();
});
byId("v7-below").querySelector("button").addEventListener("click", () => {
  byId("v7-title").focus({ preventScroll: true });
  byId("v7-title").scrollIntoView({ block: "start" });
});
byId("pick").addEventListener("change", (event) => { location.hash = event.target.value; });
window.addEventListener("hashchange", () => { show(); window.scrollTo(0, 0); });
