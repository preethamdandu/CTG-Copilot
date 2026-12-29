// The worked example of the study page. The trace is invented here and belongs to no patient.
"use strict";

const EXAMPLE_FALLS = [[150, 215, 32], [402, 440, 48]]; // start, end, bpm
const EXAMPLE_CONTRACTIONS = [[95, 190], [355, 450]];

function drawExample() {
  const bell = (second, [start, end]) => (second > start && second < end ? Math.sin((Math.PI * (second - start)) / (end - start)) ** 2 : 0);
  const seconds = Array.from({ length: 600 }, (_, second) => second);
  const sum = (parts, of) => parts.reduce((total, part) => total + of(part), 0);
  const trace = {
    fhr: seconds.map((s) => 138 + 4 * Math.sin(s / 3.1) + 2.5 * Math.sin(s / 1.3 + 1) + 2 * Math.sin(s / 17) - sum(EXAMPLE_FALLS, (fall) => fall[2] * bell(s, fall))),
    uc: seconds.map((s) => 12 + 0.8 * Math.sin(s / 5) + sum(EXAMPLE_CONTRACTIONS, (part) => 60 * bell(s, part))),
    unusable: [],
    notSeparable: [],
  };
  const marks = [
    ...EXAMPLE_FALLS.map(([start, end]) => ({ kind: "fall", start, end })),
    ...EXAMPLE_CONTRACTIONS.map(([start, end]) => ({ kind: "contraction", start, end })),
  ];
  bare = true;
  printed = 1; // the standard scale, whatever the visitor chose
  const [ruler, chart] = paper(trace, marks, (k) => `${k} min`, { id: "example-chart", "aria-label": "Invented trace of 10 minutes with two falls and two contractions marked" });
  printed = 0;
  byId("example-ruler").replaceChildren(ruler);
  byId("example-place").replaceChildren(chart);
  const spans = (parts) => parts.map(([start, end]) => `${lasting(end - start)}`).join(" and ");
  byId("example-words").textContent = `Two falls, ${spans(EXAMPLE_FALLS)} long, and two contractions, ${spans(EXAMPLE_CONTRACTIONS)} long. Baseline about 138 bpm, variability 5 to 25 bpm. Each fall is marked from the baseline down and back up, not only at its lowest part.`;
}

drawExample();
