// The saved recordings. Each is one small file, loaded when it is needed.
"use strict";

const opened = new Map();
window.openRecord = (data) => opened.set(data.record_id, data);

async function recordData(id) {
  if (!opened.has(id)) await loadScript(`records/${id}.js`);
  return opened.get(id);
}

function backgroundWords(background) {
  const yes = (value) => (value === null ? "not recorded" : value ? "yes" : "no");
  const risks = [["diabetes", "diabetes"], ["hypertension", "hypertension"], ["preeclampsia", "pre-eclampsia"]];
  const found = risks.filter(([field]) => background[field]).map(([, name]) => name);
  const unknown = risks.some(([field]) => background[field] === null);
  return [
    background.gestation_weeks === null ? "gestation not recorded" : `${background.gestation_weeks} weeks`,
    background.age === null ? "age not recorded" : `mother ${background.age} years`,
    `parity ${background.parity ?? "not recorded"}`,
    `fever: ${yes(background.fever)}`,
    `meconium: ${yes(background.meconium)}`,
    `induced: ${yes(background.induced)}`,
    `other risks: ${found.join(", ") || (unknown ? "not recorded" : "none recorded")}`,
  ].join(" · ");
}

// "None" and "cannot assess" cannot stand beside another answer.
const ALONE = ["none", "cannot assess"];
byId("ask")?.addEventListener("change", ({ target }) => {
  if (target.name !== "decelerations" || !target.checked) return;
  for (const other of document.querySelectorAll("#ask input[name=decelerations]")) {
    if (other !== target && (ALONE.includes(target.value) || ALONE.includes(other.value))) other.checked = false;
  }
});

const MY_FALLS = { shorter: "up to 3 min", prolonged: "over 3 min" };
const myFalls = (mine) => mine.decelerations.map((value) => MY_FALLS[value] || value).join(", ");

function readForm() {
  const picked = (name) => [...document.querySelectorAll(`#ask input[name=${name}]:checked`)].map((input) => input.value);
  return { baseline: byId("my-baseline").value, variability: picked("variability")[0], decelerations: picked("decelerations"), category: picked("category")[0] };
}
