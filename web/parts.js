// Parts that several pages share, in one place so that they cannot differ.
// A page asks for one with <div data-part="trace-section"></div>.
"use strict";

const PARTS = {
  "report": `
<section id="report" aria-labelledby="report-title" hidden>
  <div class="report-bar">
    <button type="button" class="main" id="report-print">Print or save as PDF</button>
    <button type="button" id="report-close">Back to the recording</button>
    <label>Minutes at the standard scale <select id="report-part">
      <option value="0">−60 to −42</option>
      <option value="14">−46 to −28</option>
      <option value="28">−32 to −14</option>
      <option value="42">−18 to 0</option>
    </select></label>
    <p class="quiet">It opens on the part with the first alert, if there is one. Choose another part above. One A4 page. Print at 100%, not "fit to page", so that 1 cm is 1 minute. It is made on your device, and nothing is sent.</p>
  </div>
  <div class="scroll-x" tabindex="0" role="region" aria-label="The report"><div id="sheet"></div></div>
</section>`,
  "reading-fields": `
<p><label for="my-baseline">Baseline</label> <input type="number" id="my-baseline" min="40" max="240" step="1" inputmode="numeric"> bpm</p>
<fieldset>
  <legend>Variability</legend>
  <label><input type="radio" name="variability" value="below"> below 5 bpm</label>
  <label><input type="radio" name="variability" value="inside"> 5 to 25 bpm</label>
  <label><input type="radio" name="variability" value="above"> above 25 bpm</label>
  <label><input type="radio" name="variability" value="cannot assess"> cannot assess</label>
</fieldset>
<fieldset>
  <legend>Decelerations</legend>
  <label><input type="checkbox" name="decelerations" value="none"> none</label>
  <label><input type="checkbox" name="decelerations" value="shorter"> up to 3 min</label>
  <label><input type="checkbox" name="decelerations" value="prolonged"> over 3 min</label>
  <label><input type="checkbox" name="decelerations" value="cannot assess"> cannot assess</label>
</fieldset>`,
  "trace-section": `
<section id="trace-section" aria-labelledby="trace-title">
  <div class="scale-bar">
    <h2 id="trace-title">Trace</h2>
    <fieldset id="speed">
      <legend>Paper speed</legend>
      <label><input type="radio" name="speed" value="1" checked> 1 cm/min</label>
      <label><input type="radio" name="speed" value="2"> 2</label>
      <label><input type="radio" name="speed" value="3"> 3</label>
    </fieldset>
    <strong id="scale-text"></strong>
  </div>
  <div class="scale-frame" id="scale-frame">
    <div id="scale-ruler"></div>
    <div id="scale-scroll" class="scroll-x" tabindex="0" role="slider" aria-label="Cursor on the trace" aria-valuemin="0" aria-valuemax="3599" aria-valuenow="0" aria-valuetext="not placed" aria-describedby="keys"></div>
  </div>
  <p id="readout"></p>
  <p id="caliper-note" role="status"></p>
  <p class="quiet" id="overview-hint">The whole hour. Drag or click to move the trace above.</p>
  <div id="overview"></div>
  <div id="replay-bar" hidden>
    <button type="button" id="replay-play">Pause</button>
    <label>Speed <select id="replay-speed">
      <option value="1">1 minute each second</option>
      <option value="2">2 minutes each second</option>
      <option value="4">4 minutes each second</option>
    </select></label>
    <label class="grow"><span id="replay-label"></span> <input type="range" id="replay-minute" min="1" max="60" step="1" value="1" aria-label="Minutes of the hour seen so far"></label>
    <button type="button" id="replay-leave">Leave the replay</button>
    <p class="quiet" id="replay-note"></p>
  </div>
  <div class="tools" role="group" aria-label="Trace tools">
    <button type="button" id="replay-open">Replay the hour</button>
    <button type="button" id="caliper" aria-pressed="false">Caliper</button>
    <button type="button" id="report-open">One-page report</button>
    <button type="button" id="copy-link">Copy link to this moment</button>
    <span class="quiet" id="link-note" role="status"></span>
  </div>
  <p class="quiet" id="trace-note"></p>
  <details class="help">
    <summary>Marks, scale and keys</summary>
    <ul class="quiet">
      <li id="mark-note"></li>
      <li>Each small square is half a centimetre: 10 bpm high. Real centimetres depend on your screen and zoom, so read against the grid, not with a ruler.</li>
      <li id="keys">Arrow keys move the cursor by 5 seconds, with Shift by 1 second, Page Up and Page Down by 1 minute. Enter sets a caliper point and Escape clears it.</li>
      <li>The caliper gives the length between two points, and the depth from the first point to the lowest rate between them.</li>
    </ul>
  </details>
</section>`,
  "alerts-section": `
<section id="alerts-section" aria-labelledby="alerts-title">
  <h2 id="alerts-title">What stands out</h2>
  <p id="no-alerts" class="note">None of these checks was met. This does not mean the trace is normal.</p>
  <p class="quiet" id="alert-times">Minutes are counted back from the end, as under the trace. Click a line to see it there.</p>
  <div id="alerts"></div>
  <p class="quiet" id="site-rule"><span class="tag">site rule</span> chosen for this site, not a FIGO rule.</p>
  <p><strong>Sinusoidal patterns are not looked for.</strong></p>
  <details class="checks">
    <summary>What is checked</summary>
    <ul class="quiet">
      <li>Heart rate below 100 or above 160 bpm for more than 10 minutes.</li>
      <li>A fall that lasts over 3 minutes, or over 5 minutes, from leaving the baseline to the return. If the rate came back for 5 seconds or more in between, the alert says how often.</li>
      <li>"Look at first" holds a fall over 5 minutes, a slow baseline, a fall over 3 minutes that has not recovered at the end, and low variability by the FIGO or NICE limit. The other alerts stay below it.</li>
      <li>Repeated falls: with more than half of the contractions in 30 minutes or longer, as FIGO defines it, and at least 3 falls.</li>
      <li>Variability below 5 bpm for more than 50 minutes (FIGO), for 30 to 50 minutes (NICE NG229 amber limit), or for more than 3 minutes inside a fall. Falls and accelerations are left out first, so that they do not hide it. Variability above 25 bpm for more than 30 minutes.</li>
      <li>More than 5 contractions in 10 minutes, twice in a row or on average over 30 minutes.</li>
      <li>Site rules, not FIGO rules: variability below 5 bpm in every 10-minute part that can be measured, falls that take up more than half of any 10 minutes, a fall of 2.5 to 3 minutes, and a last fall that has not recovered.</li>
      <li>Signal quality: heart rate missing in half or more of a 10-minute column. Where contractions cannot be judged, falls are only counted.</li>
    </ul>
  </details>
</section>`,
  "readings-section": `
<section id="readings-section" aria-labelledby="readings-title">
  <h2 id="readings-title">Readings</h2>
  <p class="quiet">Measured by code. "Inside" and "outside" refer to the FIGO 2015 normal range: baseline 110 to 160 bpm, variability 5 to 25 bpm.</p>
  <p class="quiet" id="scroll-hint" hidden>Scroll the table sideways for more columns →</p>
  <div class="readings-frame"><div id="readings" class="scroll-x"></div></div>
  <p class="quiet" id="highlight-note" role="status"></p>
  <div id="falls" class="scroll-x" tabindex="0" role="region" aria-label="Each fall, measured"></div>
  <p id="no-type">This site does not name the type of fall. Judge it from the trace.</p>
  <ul class="quiet facts">
    <li><strong>Cannot assess</strong> means that half or more of that signal is missing. Contractions are judged on their own signal.</li>
    <li><strong>Cannot separate contractions</strong> means that the signal has no clear single contractions there. The timing of falls is then not clear.</li>
    <li><strong>Not visible</strong> means that the heart rate is near its baseline for less than 2 of the 10 minutes.</li>
  </ul>
  <details id="measured">
    <summary>How these are measured</summary>
    <ul class="quiet">
      <li><strong>Baseline:</strong> it follows the trace, and is the dashed line. A new level counts when it holds for about 10 minutes. A shorter fall does not move it. In the first or last minutes of the hour, a new level shorter than that can be marked as a fall or a rise.</li>
      <li><strong>Variability is an estimate.</strong> In each minute the code takes the spread from the 10th to 90th percentile of the heart rate, not the highest to the lowest point. So it reads lower than the full height that you see (on this site's recordings, about 60% of it), and a value just under 5 may be judged normal by eye. Falls and accelerations, with 10 seconds on each side, are left out.</li>
      <li><strong>Shallow falls</strong> of 10 to 15 bpm are marked only where variability is below 5 bpm and the hour has no accelerations. FIGO counts some such falls there too (see <a href="definitions.html">Definitions</a>). They are not in the count of decelerations.</li>
      <li>A value outside the range for 10 minutes is not yet "reduced" or "increased" variability. FIGO needs more than 50 minutes below 5 bpm, or more than 30 minutes above 25 bpm.</li>
      <li><strong>Decelerations:</strong> a fall must reach 15 bpm or more below the baseline and last 15 seconds or longer in total, from leaving the baseline to the return to it (within 5 bpm). FIGO does not spell out how to time a fall, so this is our reading. If the rate is not back within a minute, the nearest point to the baseline in that minute is taken. Spikes and jumps of the signal are left out. A fall counts in the column where it starts. Neighbouring falls under a minute apart are one, unless there is a true return: 15 seconds within 5 bpm of the baseline.</li>
      <li><strong>Depth</strong> is the baseline minus the lowest rate. <strong>Timing</strong> is from the peak of the nearest contraction to the lowest point of the fall. It is not clear when no contraction matches, when contractions cannot be separated, or when that contraction may be several.</li>
      <li><strong>Why no type:</strong> in a <a href="results.html#readings-accuracy">test on invented traces</a>, only 94 of 749 slow falls got the right name.</li>
      <li><strong>Near missing signal:</strong> the fall touches a gap, so part of it may be missing or it may not be real. It is still counted.</li>
      <li>Gaps shorter than 15 seconds are bridged first and do not count as missing.</li>
    </ul>
  </details>
</section>`,
  "second": `
<section id="second" aria-labelledby="second-title" hidden>
  <h2 id="second-title">After the start of the second stage</h2>
  <p class="quiet">Trace only. Nothing is measured here, and the alerts and readings do not include it.</p>
  <details>
    <summary>Show the second-stage trace</summary>
    <p class="quiet">Minutes from the start of the second stage, at the paper speed chosen above.</p>
    <div class="scale-frame">
      <div id="second-ruler"></div>
      <div id="second-chart" class="scroll-x" tabindex="0" role="region" aria-label="Second-stage trace, scrolls sideways"></div>
    </div>
  </details>
</section>`,
};

for (const place of document.querySelectorAll("[data-part]")) {
  const box = document.createElement("template");
  box.innerHTML = PARTS[place.dataset.part];
  place.replaceWith(box.content);
}
