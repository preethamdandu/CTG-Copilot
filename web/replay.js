// The hour unfolds minute by minute. Each view holds only what the code found in the signal seen so far.
"use strict";

const CHANGING = ["hour", "marks", "alerts", "alert_groups", "falls_in_30", "not_checked"];
let replay = null; // { whole, minute, playing, timer }

// Rebuild every minute from the saved changes. scripts/build_demo.py has the same in Python.
function minutesOf(whole, steps) {
  const now = { columns: Array(6).fill(null) };
  const trace = { baseline: Array(360).fill(null) };
  return steps.map((step, k) => {
    for (const key of CHANGING) if (key in step) now[key] = step[key];
    now.columns = now.columns.map((column, c) => step.columns?.[c] ?? column);
    for (const key of ["uc_unusable", "uc_not_separable"]) if (key in step) trace[key] = step[key];
    if (step.baseline) {
      const [first, values] = step.baseline;
      trace.baseline = trace.baseline.map((v, p) => (p >= first && p < first + values.length ? values[p - first] : v));
    }
    const seen = 60 * (k + 1);
    const until = (values, end) => values.map((v, second) => (second < end ? v : null));
    return {
      ...now, whole, ends: whole.ends, second_stage: null, record_id: whole.record_id,
      trace: { ...trace, fhr: until(whole.trace.fhr, seen - step.gap), uc: until(whole.trace.uc, seen) },
    };
  });
}

async function showMinute(minute) {
  const mine = replay;
  mine.minute = minute;
  let view;
  try {
    view = await window.replayMinute(minute);
  } catch {
    if (replay === mine) {
      pause();
      byId("replay-note").textContent = "The replay could not be loaded. Check the connection and try again.";
    }
    return;
  }
  if (replay !== mine || mine.minute !== minute) return; // left, or moved on meanwhile
  drawFindings(view);
  const scroll = byId("scale-scroll");
  scroll.scrollLeft = (minute / 60) * scroll.scrollWidth - 0.85 * scroll.clientWidth;
  const slider = byId("replay-minute");
  slider.value = minute;
  slider.setAttribute("aria-valuetext", `${60 - minute} minutes before the end`);
  byId("replay-label").textContent = minute === 60 ? "0 min" : `−${60 - minute} min`;
  byId("replay-bar").dataset.minute = minute;
}

function pause() {
  clearTimeout(replay.timer);
  replay.playing = false;
  byId("replay-play").textContent = "Play";
}

function next() {
  const mine = replay;
  mine.timer = setTimeout(async () => {
    await showMinute(mine.minute + 1);
    if (replay !== mine || !mine.playing) return;
    if (mine.minute >= 60) pause();
    else next();
  }, 1000 / Number(byId("replay-speed").value));
}

async function play() {
  const mine = replay;
  mine.playing = true;
  byId("replay-play").textContent = "Pause";
  if (mine.minute >= 60) await showMinute(1);
  if (replay === mine && mine.playing) next();
}

async function startReplay() {
  if (!shownData) return;
  replay = { whole: shownData, minute: 1, playing: false, timer: 0 };
  document.body.classList.add("replaying");
  byId("replay-bar").hidden = false;
  byId("replay-open").hidden = true;
  byId("copy-link").hidden = true;
  byId("report-open").hidden = true;
  byId("replay-note").textContent = bare
    ? "Only the trace unfolds. What the code found stays hidden until you give your own reading."
    : "The readings and alerts use only the signal seen so far, so they can still change. A 10-minute column fills when its time is over.";
  clearTools();
  byId("replay-play").focus();
  await showMinute(1);
  if (replay && replay.minute === 1) play();
}

function endReplay() {
  if (!replay) return;
  clearTimeout(replay.timer);
  replay = null;
  document.body.classList.remove("replaying");
  byId("replay-bar").hidden = true;
  delete byId("replay-bar").dataset.minute;
  byId("replay-open").hidden = false;
  byId("copy-link").hidden = !window.linkTo;
  byId("report-open").hidden = bare;
}

byId("replay-open").addEventListener("click", startReplay);
byId("replay-play").addEventListener("click", () => (replay.playing ? pause() : play()));
byId("replay-minute").addEventListener("input", (event) => {
  pause();
  showMinute(Number(event.target.value));
});
byId("replay-leave").addEventListener("click", () => {
  const { whole } = replay;
  endReplay();
  drawFindings(whole);
  byId("replay-open").focus();
});
byId("copy-link").hidden = true; // until a page says how to link to a moment
