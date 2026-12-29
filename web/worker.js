// Runs the project's own Python (ctg/ and viewer/) in the browser with Pyodide.
// Everything is loaded first, from this site. Then every way to send data is removed.
// Only after that does the page hand over the file.
import { loadPyodide } from "./vendor/pyodide/pyodide.mjs";

const ROOT = new URL("../", import.meta.url);
const ENGINE = new URL("vendor/pyodide/", import.meta.url).href;
const HOME = "/home/pyodide/site";
const FILES = [
  "config.yaml",
  "evals/splits/test_half_b_record_ids.txt",
  ...["__init__", "config", "features", "figo", "inputs5", "preprocess", "sealed", "window"].map((name) => `ctg/${name}.py`),
  ...["__init__", "measure", "hour", "display", "open_file"].map((name) => `viewer/${name}.py`),
];
const SENDERS = [
  "fetch", "XMLHttpRequest", "WebSocket", "WebSocketStream", "EventSource", "WebTransport", "RTCPeerConnection",
  "Worker", "SharedWorker", "BroadcastChannel", "importScripts", "indexedDB", "caches", "fetchLater",
];

async function text(name) {
  const reply = await fetch(new URL(name, ROOT));
  if (!reply.ok) throw new Error(`${name}: ${reply.status}`);
  return reply.text();
}

function removeSenders() {
  for (const name of SENDERS) {
    for (let owner = self; owner; owner = Object.getPrototypeOf(owner)) {
      if (Object.hasOwn(owner, name)) delete owner[name];
    }
    Object.defineProperty(self, name, { value: undefined, writable: false, configurable: false });
  }
}

async function start() {
  const [python, ...sources] = await Promise.all([
    loadPyodide({ indexURL: ENGINE, packageBaseUrl: ENGINE, packages: ["numpy", "pyyaml"] }),
    ...FILES.map(text),
  ]);
  FILES.forEach((name, k) => {
    python.FS.mkdirTree(`${HOME}/${name}`.replace(/\/[^/]*$/, ""));
    python.FS.writeFile(`${HOME}/${name}`, sources[k]);
  });
  python.runPython(`
import sys
sys.path.insert(0, "${HOME}")
from viewer.open_file import answer, so_far

def read(names, parts):
    return answer({name: part.to_bytes() for name, part in zip(names, parts)})
`);
  const read = python.globals.get("read");
  const soFar = python.globals.get("so_far");
  removeSenders();
  self.onmessage = ({ data }) => {
    self.postMessage({ answer: data.minute === null ? read(data.names, data.parts) : soFar(data.minute) });
  };
  self.postMessage({ ready: true });
}

start().catch((error) => self.postMessage({ failed: String(error) }));
