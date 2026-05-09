#!/usr/bin/env python3
import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional


ROOT = Path(__file__).resolve().parent
DEFAULT_STREAM = ROOT / "computer_light_sync.py"


INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Computer Light Sync</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #101114;
      --panel: #191b20;
      --panel-2: #20242b;
      --text: #e9eef4;
      --muted: #9aa6b2;
      --line: #333944;
      --accent: #5fc7a1;
      --warn: #f0b35a;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      background: var(--bg);
      color: var(--text);
      font: 14px/1.4 system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    main {
      width: min(1180px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 24px 0;
      display: grid;
      gap: 16px;
    }
    header {
      display: flex;
      align-items: end;
      justify-content: space-between;
      gap: 16px;
      padding-bottom: 4px;
      border-bottom: 1px solid var(--line);
    }
    h1 {
      margin: 0;
      font-size: 20px;
      font-weight: 650;
      letter-spacing: 0;
    }
    .status {
      display: flex;
      gap: 10px;
      align-items: center;
      color: var(--muted);
      white-space: nowrap;
    }
    .dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--warn);
      box-shadow: 0 0 0 3px color-mix(in srgb, var(--warn), transparent 75%);
    }
    .dot.live {
      background: var(--accent);
      box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent), transparent 75%);
    }
    .layout {
      display: grid;
      grid-template-columns: minmax(360px, 1.35fr) minmax(300px, 0.9fr);
      gap: 16px;
      align-items: start;
    }
    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 16px;
    }
    .panel h2 {
      margin: 0 0 12px;
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }
    .screen {
      aspect-ratio: 16 / 9;
      display: grid;
      grid-template-columns: 36px 1fr 36px;
      grid-template-rows: 36px 1fr 36px;
      gap: 6px;
      min-height: 240px;
    }
    .edge {
      display: grid;
      gap: 3px;
      min-width: 0;
      min-height: 0;
    }
    .edge.top, .edge.bottom { grid-template-columns: repeat(10, 1fr); }
    .edge.left, .edge.right { grid-template-rows: repeat(10, 1fr); }
    .swatch {
      border-radius: 4px;
      border: 1px solid rgb(255 255 255 / 0.12);
      min-width: 0;
      min-height: 0;
    }
    .avg {
      border-radius: 6px;
      border: 1px solid rgb(255 255 255 / 0.12);
      display: grid;
      place-items: center;
      color: rgb(255 255 255 / 0.88);
      font-size: clamp(20px, 5vw, 58px);
      font-weight: 750;
      text-shadow: 0 1px 12px rgb(0 0 0 / 0.55);
      overflow: hidden;
    }
    .corner {
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 4px;
    }
    .metrics {
      display: grid;
      gap: 12px;
    }
    .metric {
      padding: 12px;
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 8px;
    }
    .metric-head {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 8px;
      color: var(--muted);
    }
    .metric-value {
      color: var(--text);
      font-variant-numeric: tabular-nums;
    }
    .bar {
      height: 14px;
      overflow: hidden;
      border-radius: 999px;
      background: #0c0d10;
      border: 1px solid var(--line);
    }
    .fill {
      height: 100%;
      width: 0%;
      background: linear-gradient(90deg, #5fc7a1, #f0b35a);
      transition: width 80ms linear;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    pre {
      max-height: 260px;
      overflow: auto;
      margin: 0;
      padding: 12px;
      border-radius: 8px;
      background: #0c0d10;
      border: 1px solid var(--line);
      color: #cfd8e3;
      font: 12px/1.45 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    }
    @media (max-width: 760px) {
      main { width: min(100vw - 20px, 1180px); padding: 14px 0; }
      header { align-items: start; flex-direction: column; }
      .layout { grid-template-columns: 1fr; }
      .screen {
        grid-template-columns: 28px 1fr 28px;
        grid-template-rows: 28px 1fr 28px;
        gap: 4px;
        min-height: 190px;
      }
      .grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <main>
    <header>
      <h1>Computer Light Sync</h1>
      <div class="status"><span id="dot" class="dot"></span><span id="statusText">Connecting</span></div>
    </header>
    <section class="layout">
      <div class="panel">
        <h2>Monitor Color</h2>
        <div class="screen">
          <div class="corner"></div>
          <div id="top" class="edge top"></div>
          <div class="corner"></div>
          <div id="left" class="edge left"></div>
          <div id="avg" class="avg">RGB</div>
          <div id="right" class="edge right"></div>
          <div class="corner"></div>
          <div id="bottom" class="edge bottom"></div>
          <div class="corner"></div>
        </div>
      </div>
      <div class="metrics">
        <div class="panel">
          <h2>Audio</h2>
          <div class="metric">
            <div class="metric-head"><span>RMS level</span><span id="audioLevel" class="metric-value">0.000</span></div>
            <div class="bar"><div id="audioFill" class="fill"></div></div>
          </div>
          <div class="metric">
            <div class="metric-head"><span>Peak</span><span id="audioPeak" class="metric-value">0.000</span></div>
            <div class="bar"><div id="peakFill" class="fill"></div></div>
          </div>
        </div>
        <div class="panel">
          <h2>Notifications</h2>
          <div class="grid">
            <div class="metric">
              <div class="metric-head"><span>Active</span><span id="activeNotifications" class="metric-value">0</span></div>
            </div>
            <div class="metric">
              <div class="metric-head"><span>Recent</span><span id="recentNotifications" class="metric-value">0</span></div>
            </div>
          </div>
        </div>
        <div class="panel">
          <h2>Raw Sample</h2>
          <pre id="raw">{}</pre>
        </div>
      </div>
    </section>
  </main>
  <script>
    const edges = ["top", "right", "bottom", "left"];
    const state = {
      dot: document.getElementById("dot"),
      statusText: document.getElementById("statusText"),
      avg: document.getElementById("avg"),
      raw: document.getElementById("raw"),
      audioLevel: document.getElementById("audioLevel"),
      audioPeak: document.getElementById("audioPeak"),
      audioFill: document.getElementById("audioFill"),
      peakFill: document.getElementById("peakFill"),
      activeNotifications: document.getElementById("activeNotifications"),
      recentNotifications: document.getElementById("recentNotifications"),
    };

    function rgb(color) {
      if (!Array.isArray(color)) return "rgb(0 0 0)";
      return `rgb(${color[0]} ${color[1]} ${color[2]})`;
    }

    function ensureSwatches(edge, count) {
      const el = document.getElementById(edge);
      while (el.children.length < count) {
        const swatch = document.createElement("div");
        swatch.className = "swatch";
        el.appendChild(swatch);
      }
      while (el.children.length > count) {
        el.lastElementChild.remove();
      }
      return el.children;
    }

    function pct(value) {
      return `${Math.max(0, Math.min(100, value * 100))}%`;
    }

    function render(payload) {
      state.raw.textContent = JSON.stringify(payload, null, 2);
      state.dot.classList.add("live");
      state.statusText.textContent = `Live ${new Date(payload.ts * 1000).toLocaleTimeString()}`;

      const video = payload.video;
      if (video) {
        state.avg.style.background = rgb(video.avg);
        state.avg.textContent = video.avg.join(", ");
        for (const edge of edges) {
          const colors = video.border?.[edge] || [];
          const swatches = ensureSwatches(edge, colors.length);
          colors.forEach((color, idx) => {
            swatches[idx].style.background = rgb(color);
            swatches[idx].title = `${edge} ${idx}: ${color.join(", ")}`;
          });
        }
      }

      const audio = payload.audio || {};
      const level = Number(audio.level || 0);
      const peak = Number(audio.peak || 0);
      state.audioLevel.textContent = level.toFixed(3);
      state.audioPeak.textContent = peak.toFixed(3);
      state.audioFill.style.width = pct(level);
      state.peakFill.style.width = pct(peak);

      const notifications = payload.notifications || {};
      state.activeNotifications.textContent = notifications.active || 0;
      state.recentNotifications.textContent = notifications.recent || 0;

      const errorCount = Object.keys(payload.errors || {}).length;
      if (errorCount) {
        state.statusText.textContent += `, ${errorCount} error${errorCount === 1 ? "" : "s"}`;
      }
    }

    const events = new EventSource("/events");
    events.onmessage = (event) => render(JSON.parse(event.data));
    events.onerror = () => {
      state.dot.classList.remove("live");
      state.statusText.textContent = "Reconnecting";
    };
  </script>
</body>
</html>
"""


class StreamState:
    def __init__(self, cmd: list[str]) -> None:
        self.cmd = cmd
        self.condition = threading.Condition()
        self.latest: Optional[str] = None
        self.error: Optional[str] = None
        self.proc: Optional[subprocess.Popen[str]] = None
        self.thread: Optional[threading.Thread] = None
        self.stop = threading.Event()

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _publish(self, line: str) -> None:
        with self.condition:
            self.latest = line
            self.condition.notify_all()

    def _run(self) -> None:
        while not self.stop.is_set():
            try:
                self.proc = subprocess.Popen(
                    self.cmd,
                    cwd=str(ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                    start_new_session=True,
                )
            except OSError as exc:
                self.error = str(exc)
                self._publish(json.dumps({"ts": time.time(), "errors": {"stream": str(exc)}}))
                self.stop.wait(1.0)
                continue

            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                if self.stop.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    json.loads(line)
                except json.JSONDecodeError:
                    continue
                self.error = None
                self._publish(line)

            if self.stop.is_set():
                break
            stderr = ""
            if self.proc.stderr is not None:
                try:
                    stderr = self.proc.stderr.read().strip()
                except OSError:
                    stderr = ""
            message = stderr or "stream process exited"
            self.error = message
            self._publish(json.dumps({"ts": time.time(), "errors": {"stream": message}}))
            self.stop.wait(1.0)

    def shutdown(self) -> None:
        self.stop.set()
        with self.condition:
            self.condition.notify_all()
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                return
            try:
                self.proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL)


class VisualizerHandler(BaseHTTPRequestHandler):
    server_version = "ComputerLightSyncVisualizer/1.0"

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(INDEX_HTML.encode("utf-8"))
            return
        if self.path == "/events":
            self.handle_events()
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"{self.address_string()} - {fmt % args}", file=sys.stderr)

    def handle_events(self) -> None:
        stream: StreamState = self.server.stream_state  # type: ignore[attr-defined]
        stream.start()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        last_sent: Optional[str] = None
        while not stream.stop.is_set():
            with stream.condition:
                stream.condition.wait(timeout=2.0)
                line = stream.latest
            if not line or line == last_sent:
                try:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
                continue
            try:
                self.wfile.write(f"data: {line}\n\n".encode("utf-8"))
                self.wfile.flush()
                last_sent = line
            except (BrokenPipeError, ConnectionResetError):
                return


class VisualizerServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], stream_state: StreamState) -> None:
        super().__init__(address, VisualizerHandler)
        self.stream_state = stream_state


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Serve a localhost web visualizer for the light sync stream.")
    parser.add_argument("--host", default="127.0.0.1", help="bind host")
    parser.add_argument("--port", type=int, default=8765, help="bind port")
    parser.add_argument(
        "stream_args",
        nargs=argparse.REMAINDER,
        help="arguments for computer_light_sync.py, usually after --",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    stream_args = args.stream_args
    if stream_args[:1] == ["--"]:
        stream_args = stream_args[1:]

    cmd = [sys.executable, str(DEFAULT_STREAM), *stream_args]
    stream_state = StreamState(cmd)
    server = VisualizerServer((args.host, args.port), stream_state)

    def handle_signal(signum: int, _frame: object) -> None:
        stream_state.shutdown()
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    url = f"http://{args.host}:{args.port}"
    print(f"Serving {url}")
    print("Stream command:", " ".join(cmd))
    try:
        server.serve_forever()
    finally:
        stream_state.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
