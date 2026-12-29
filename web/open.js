// Open an own recording. The file is read here and in the worker, and never sent.
"use strict";

const MAX_BYTES = 20 * 1000 * 1000;
let engine = null; // a promise of the worker, once its network access is gone

function message(text) {
  byId("message").textContent = text;
  byId("message").hidden = !text;
}

// The worker is started from a blob so that the security policy of this page also covers it.
function startEngine() {
  return new Promise((resolve, reject) => {
    const code = `import ${JSON.stringify(new URL("worker.js", location.href).href)};`;
    const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
    const worker = new Worker(url, { type: "module" });
    worker.onerror = () => reject(new Error("the worker did not start"));
    worker.onmessage = ({ data }) => (data.ready ? resolve(worker) : reject(new Error(data.failed)));
  });
}

function ask(worker, names, parts, minute = null) {
  return new Promise((resolve, reject) => {
    worker.onerror = () => reject(new Error("the reader stopped"));
    worker.onmessage = ({ data }) => resolve(JSON.parse(data.answer));
    worker.postMessage({ names, parts, minute }, parts.map((part) => part.buffer));
  });
}

function draw(data) {
  message("");
  byId("reading").hidden = false;
  byId("which-hour").textContent = `The last hour before the end of ${data.ends}.`;
  endReplay();
  closeReport(false);
  drawFindings(data);
}

function drawFindings(data) {
  drawTrace(data, data.ends);
  drawAlerts(data);
  drawReadings(data);
}

// The reader still has the signal in memory and reads it again up to the minute.
window.replayMinute = async (minute) => {
  const whole = shownData.whole || shownData;
  return { ...(await ask(await engine, [], [], minute)), ends: whole.ends, second_stage: null, whole };
};

async function open(files) {
  document.body.dataset.ready = "no";
  byId("reading").hidden = true;
  shownData = null;
  byId("file").disabled = true;
  try {
    if (files.some((file) => file.size > MAX_BYTES)) {
      message("Not opened. The file is larger than 20 MB, more than a CTG recording needs.");
      return;
    }
    message("Getting the reader ready. The first time, this loads about 18 MB from this site.");
    engine ||= startEngine();
    const worker = await engine;
    message("Reading the recording on your device…");
    const parts = await Promise.all(files.map(async (file) => new Uint8Array(await file.arrayBuffer())));
    const data = await ask(worker, files.map((file) => file.name), parts);
    if (data.refused) message(`Not opened. ${data.refused}`);
    else draw(data);
  } catch {
    engine = null;
    message("The reader could not be started. Check the connection and try again. It needs a current browser.");
  } finally {
    byId("file").disabled = false;
    document.body.dataset.ready = "yes";
  }
}

// Forget the last choice, so that the same file can be chosen again after it was corrected.
byId("file").addEventListener("click", () => { byId("file").value = ""; });
byId("file").addEventListener("change", () => {
  const files = [...byId("file").files];
  if (files.length) open(files);
});
if (location.protocol === "file:") {
  byId("file").disabled = true;
  message("This page works only on the website, not when it is opened as a file from a folder.");
}
document.body.dataset.ready = "yes";
