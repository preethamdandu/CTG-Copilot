// A short tour for the first visit. Only "seen" is remembered, in this browser.
"use strict";

const STOPS = [
  ["#trace-section", "The last hour, at the usual paper scale. Point, tap or use the arrow keys to read a value."],
  [".self", "The code's marks and alerts stay hidden until you give your own reading, or untick this."],
  ["#trace-section .tools", "Replay the hour as it unfolded, or measure a fall. After your reading you can print one page."],
  ["nav.site", "Practice on 10 recordings, or open your own file. It never leaves your device."],
];
let stop = -1;

function remember() {
  try { localStorage.setItem("tour-seen", "yes"); } catch { /* storage is blocked: the offer comes again */ }
}

function wasSeen() {
  try { return localStorage.getItem("tour-seen") === "yes"; } catch { return false; }
}

function leaveStop() {
  document.querySelector(".toured")?.classList.remove("toured");
}

function endTour() {
  leaveStop();
  const inside = byId("tour").contains(document.activeElement);
  byId("tour").hidden = true;
  remember();
  if (inside) byId("main").focus({ preventScroll: true });
}

function showStop(k) {
  leaveStop();
  stop = k;
  const [place, words] = STOPS[k];
  const target = document.querySelector(place);
  byId("tour").hidden = false;
  byId("tour").classList.add("running");
  byId("tour-count").textContent = `${k + 1} of ${STOPS.length}`;
  byId("tour-text").textContent = words;
  byId("tour-back").hidden = k === 0;
  byId("tour-next").textContent = k === STOPS.length - 1 ? "Done" : "Next";
  byId("tour-skip").hidden = k === STOPS.length - 1;
  target.classList.add("toured");
  const top = target.getBoundingClientRect().top + window.scrollY;
  window.scrollTo(0, Math.max(0, top - document.querySelector(".notice").offsetHeight - 24));
  byId("tour-text").focus({ preventScroll: true });
}

byId("tour-next").addEventListener("click", () => (stop === STOPS.length - 1 ? endTour() : showStop(stop + 1)));
byId("tour-back").addEventListener("click", () => showStop(stop - 1));
byId("tour-skip").addEventListener("click", endTour);
byId("tour-again").addEventListener("click", () => showStop(0));
byId("tour").addEventListener("keydown", (event) => { if (event.key === "Escape") endTour(); });
byId("tour").hidden = wasSeen();
