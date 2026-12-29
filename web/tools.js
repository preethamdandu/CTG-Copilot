// The cursor, the caliper and the link to a moment. All of them only read what is on the page.
"use strict";

let cursor = null; // second of the hour
let points = []; // caliper: one or two seconds of the hour
let onPair = null; // a page can take the two points itself, as the study page does

const cursorAt = () => cursor;
const round = (value) => Math.floor(value + 0.5);

function clock(second) {
  const left = HOUR_SECONDS - second;
  return left ? `−${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` : "0:00";
}

function rateWords(second) {
  const { fhr, baseline } = shownData.trace;
  const rate = fhr[second];
  if (rate === null) return "no signal";
  const base = bare ? null : baseline[Math.min(baseline.length - 1, round(second / BASELINE_SECONDS))];
  const away = base === null ? null : round(Math.abs(rate - base));
  const place = away === null ? "" : away === 0 ? " · at the baseline" : ` · ${away} ${rate < base ? "below" : "above"} baseline`;
  return `${round(rate)} bpm${place}`;
}

function caliperWords([start, end]) {
  const rates = shownData.trace.fhr.slice(start, end + 1);
  const seen = rates.filter((v) => v !== null);
  const length = `${lasting(end - start)} long`;
  if (!seen.length || rates[0] === null) return `${length} · no heart rate at the first point, so no depth`;
  const [first, low] = [round(rates[0]), round(Math.min(...seen))];
  return `${length} · ${first - low} bpm deep, from ${first} to ${low}`;
}

function setCursor(second) {
  cursor = Math.max(0, Math.min(HOUR_SECONDS - 1, Math.round(second)));
  drawTools();
}

function setPoint() {
  if (cursor === null) return;
  points = points.length === 1 ? [points[0], cursor].sort((a, b) => a - b) : [cursor];
  if (points.length === 2 && points[0] === points[1]) points = [cursor];
  if (points.length === 2 && onPair) {
    const pair = points;
    points = [];
    onPair(pair);
  }
  drawTools();
}

function clearTools() {
  cursor = null;
  points = [];
  byId("link-note").textContent = "";
}

function drawTools() {
  const chart = byId("scale-chart");
  const box = byId("scale-scroll");
  if (!chart || !shownData) return;
  for (const old of chart.querySelectorAll(".cursor, .caliper, .point")) old.remove();
  const x = (second) => (second / 60) * speed() * CM;
  const bottom = UC_TOP + UC_HEIGHT;
  if (points.length === 2) chart.append(svg("rect", { x: x(points[0]), width: x(points[1] - points[0]), y: 0, height: bottom, class: "caliper" }));
  for (const point of points) chart.append(svg("line", { x1: x(point), x2: x(point), y1: 0, y2: bottom, class: "point" }));
  if (cursor !== null) chart.append(svg("line", { x1: x(cursor), x2: x(cursor), y1: 0, y2: bottom, class: "cursor" }));
  const inside = bare || cursor === null ? -1 : shownData.marks.filter(isListed).findIndex((mark) => cursor >= mark.start && cursor < mark.end);
  const words = cursor === null ? "" : `${clock(cursor)} · ${rateWords(cursor)}${inside < 0 ? "" : ` · fall ${inside + 1}`}`;
  byId("readout").textContent = words || "Point at the trace, or tap it, to read a value.";
  box.setAttribute("aria-valuenow", cursor ?? 0);
  box.setAttribute("aria-valuetext", words || "not placed");
  const active = points.length || byId("caliper").getAttribute("aria-pressed") === "true";
  byId("caliper-note").textContent = !active ? "" : points.length === 2 ? caliperWords(points) : points.length === 1 ? (onPair ? "Now choose the end." : "Now choose the second point.") : "Choose the first point on the trace.";
}

function measuring(on) {
  byId("caliper").setAttribute("aria-pressed", String(on));
  points = [];
  drawTools();
}

const scroller = byId("scale-scroll");
const secondAt = (event) => ((event.clientX - byId("scale-chart").getBoundingClientRect().left) / (speed() * CM)) * 60;
scroller.addEventListener("pointermove", (event) => { if (event.pointerType === "mouse" && shownData) setCursor(secondAt(event)); });
scroller.addEventListener("click", (event) => {
  if (!shownData) return;
  setCursor(secondAt(event));
  if (onPair || byId("caliper").getAttribute("aria-pressed") === "true") setPoint();
});
scroller.addEventListener("keydown", (event) => {
  if (!shownData || event.altKey || event.ctrlKey || event.metaKey) return;
  const step = event.shiftKey ? 1 : 5;
  const now = cursor ?? Math.round(((scroller.scrollLeft + scroller.clientWidth / 2) / scroller.scrollWidth) * HOUR_SECONDS);
  const to = { ArrowRight: now + step, ArrowUp: now + step, ArrowLeft: now - step, ArrowDown: now - step, PageDown: now + 60, PageUp: now - 60, Home: 0, End: HOUR_SECONDS }[event.key];
  if (to !== undefined) {
    setCursor(cursor === null && to !== 0 && to !== HOUR_SECONDS ? now : to);
    const place = (cursor / HOUR_SECONDS) * scroller.scrollWidth;
    if (cursor === HOUR_SECONDS - 1) scroller.scrollLeft = scroller.scrollWidth;
    else if (place < scroller.scrollLeft + 24 || place > scroller.scrollLeft + scroller.clientWidth - 24) centreOn(cursor / HOUR_SECONDS);
  } else if (event.key === "Enter") setPoint();
  else if (event.key === "Escape") measuring(false);
  else return;
  event.preventDefault();
});
byId("caliper").addEventListener("click", () => measuring(byId("caliper").getAttribute("aria-pressed") !== "true"));

// Only a saved recording has an address that others can open.
byId("copy-link").addEventListener("click", async () => {
  const moment = cursor ?? Math.round(((scroller.scrollLeft + scroller.clientWidth / 2) / scroller.scrollWidth) * HOUR_SECONDS);
  const link = window.linkTo(moment);
  try {
    await navigator.clipboard.writeText(link);
    byId("link-note").textContent = `Link to ${clock(moment)} copied.`;
  } catch {
    byId("link-note").textContent = `Copy this link: ${link}`;
  }
});
