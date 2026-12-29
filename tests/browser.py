"""Drive a real Chrome against a local server that uses the same paths as the public site."""

from __future__ import annotations

import asyncio
import base64
import functools
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import aiohttp

from ctg.config import repo_root

CHROMES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium")
CHROME = next((found for name in CHROMES if (found := shutil.which(name))), None)
PREFIX = "/CTG-Copilot"


class _Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript", ".wasm": "application/wasm"}

    def translate_path(self, path: str) -> str:
        return super().translate_path(path.removeprefix(PREFIX) if path.startswith(PREFIX + "/") else "/no-such-file")

    def log_message(self, *_args: object) -> None:
        pass


class Site:
    """The repository served at http://127.0.0.1:<port>/CTG-Copilot/, like GitHub Pages."""

    def __enter__(self) -> Site:
        handler = functools.partial(_Handler, directory=str(repo_root()))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        self.url = f"{self.origin}{PREFIX}/web/"
        return self

    def __exit__(self, *_exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()


class Browser:
    """One tab. ``events`` keeps every request, console message and page error."""

    def __init__(self, width: int = 1360, height: int = 900, phone: bool = False, dark: bool = False) -> None:
        self.size = (width, height, phone)
        self.dark = dark

    def __enter__(self) -> Browser:
        self.profile = tempfile.mkdtemp()
        self.process = subprocess.Popen(
            [CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0",
             f"--user-data-dir={self.profile}", *os.environ.get("CHROME_FLAGS", "").split(), "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.loop = asyncio.new_event_loop()
        self.events: list[dict[str, Any]] = []
        self.count = 0
        self.workers: list[str] = []
        self.loop.run_until_complete(self._connect())
        for domain in ("Page", "Runtime", "Log", "Network", "DOM"):
            self.call(f"{domain}.enable")
        width, height, phone = self.size
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=phone)
        self.scheme(self.dark)
        # Requests of web workers are reported only for attached workers.
        self.call("Target.setAutoAttach", autoAttach=True, waitForDebuggerOnStart=True, flatten=True)
        return self

    def __exit__(self, *_exc: object) -> None:
        self.loop.run_until_complete(self.session.close())
        self.loop.close()
        self.process.terminate()
        self.process.wait()
        shutil.rmtree(self.profile, ignore_errors=True)

    async def _connect(self) -> None:
        port_file = Path(self.profile) / "DevToolsActivePort"
        for _ in range(150):
            if port_file.is_file() and port_file.read_text().strip():
                break
            await asyncio.sleep(0.1)
        port = port_file.read_text().split()[0]
        pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
        target = next(page for page in pages if page["type"] == "page")
        self.session = aiohttp.ClientSession()
        self.socket = await self.session.ws_connect(target["webSocketDebuggerUrl"], max_msg_size=0)

    async def _send(self, method: str, params: dict[str, Any], session: str | None = None) -> int:
        self.count += 1
        message = {"id": self.count, "method": method, "params": params} | ({"sessionId": session} if session else {})
        await self.socket.send_json(message)
        return self.count

    async def _receive(self) -> dict[str, Any]:
        reply = json.loads((await self.socket.receive()).data)
        if "method" in reply:
            self.events.append(reply)
            if reply["method"] == "Target.attachedToTarget":
                worker = reply["params"]["sessionId"]
                self.workers.append(worker)
                await self._send("Network.enable", {}, worker)
                await self._send("Runtime.enable", {}, worker)
                await self._send("Runtime.runIfWaitingForDebugger", {}, worker)
        return reply

    async def _call(self, method: str, params: dict[str, Any], session: str | None = None) -> dict[str, Any]:
        number = await self._send(method, params, session)
        while True:
            reply = await self._receive()
            if reply.get("id") == number:
                if "error" in reply:
                    raise RuntimeError(reply["error"])
                return reply["result"]

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        return self.loop.run_until_complete(asyncio.wait_for(self._call(method, params), 60))

    def js(self, expression: str, worker: str | None = None) -> Any:
        """Run in the page, or in one of ``self.workers``."""
        params = {"expression": expression, "returnByValue": True, "awaitPromise": True}
        reply = self.loop.run_until_complete(asyncio.wait_for(self._call("Runtime.evaluate", params, worker), 60))
        if "exceptionDetails" in reply:
            raise RuntimeError(reply["exceptionDetails"].get("exception", reply["exceptionDetails"]))
        return reply["result"].get("value")

    def wait(self, expression: str, seconds: float = 15) -> Any:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if value := self.js(expression):
                return value
            time.sleep(0.05)
        raise TimeoutError(expression)

    def open(self, url: str, ready: str = "document.readyState === 'complete'") -> None:
        # Without the wait, a change of the part after "#" only would stay on the old page.
        self.call("Page.navigate", url="about:blank")
        self.wait("location.href === 'about:blank' && document.readyState === 'complete'")
        self.call("Page.navigate", url=url)
        self.wait(f"location.href !== 'about:blank' && ({ready})")

    def scheme(self, dark: bool) -> None:
        self.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if dark else "light"}])

    def click(self, selector: str) -> None:
        x, y = self.js(
            f"(()=>{{const e=document.querySelector({json.dumps(selector)});e.scrollIntoView({{block:'center',inline:'center'}});"
            "const r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()"
        )
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

    def key(self, name: str, code: int, text: str = "") -> None:
        self.call("Input.dispatchKeyEvent", type="keyDown", key=name, code=name, windowsVirtualKeyCode=code, **({"text": text} if text else {}))
        self.call("Input.dispatchKeyEvent", type="keyUp", key=name, code=name, windowsVirtualKeyCode=code)

    def choose_files(self, selector: str, paths: list[Path]) -> None:
        root = self.call("DOM.getDocument")["root"]["nodeId"]
        node = self.call("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
        self.call("DOM.setFileInputFiles", nodeId=node, files=[str(path) for path in paths])

    def screenshot(self, path: Path, full: bool = False, clip: dict[str, float] | None = None) -> None:
        if full:
            width, height = self.js("[innerWidth, document.documentElement.scrollHeight]")
            clip = {"x": 0, "y": 0, "width": width, "height": height}
        extra = {"clip": {**clip, "scale": clip.get("scale", 1)}} if clip else {}
        data = self.call("Page.captureScreenshot", format="png", captureBeyondViewport=bool(clip), **extra)
        path.write_bytes(base64.b64decode(data["data"]))

    def requests(self) -> list[str]:
        self.js("1")  # collect events that are still in the socket
        return [e["params"]["request"]["url"] for e in self.events if e["method"] == "Network.requestWillBeSent"]

    def problems(self) -> list[str]:
        """Page errors and console errors."""
        self.js("1")
        found = [str(e["params"]) for e in self.events if e["method"] == "Runtime.exceptionThrown"]
        found += [str(e["params"]) for e in self.events if e["method"] == "Runtime.consoleAPICalled" and e["params"]["type"] == "error"]
        found += [str(e["params"]["entry"]) for e in self.events if e["method"] == "Log.entryAdded" and e["params"]["entry"]["level"] == "error"]
        return found
