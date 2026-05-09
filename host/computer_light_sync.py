#!/usr/bin/env python3
import argparse
import json
import math
import os
import re
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
import tty
from dataclasses import dataclass, field
from typing import Optional


Color = tuple[int, int, int]


BAUD_RATES = {
    9600: termios.B9600,
    19200: termios.B19200,
    38400: termios.B38400,
    57600: termios.B57600,
    115200: termios.B115200,
    230400: termios.B230400,
    460800: termios.B460800,
    500000: termios.B500000,
    576000: termios.B576000,
    921600: termios.B921600,
}


def clamp_u8(value: int) -> int:
    return max(0, min(255, int(value)))


def parse_ppm(data: bytes) -> tuple[int, int, int, memoryview]:
    """Parse binary P6 PPM bytes and return width, height, maxval, pixels."""
    pos = 0
    tokens: list[bytes] = []
    length = len(data)

    while len(tokens) < 4:
        while pos < length and data[pos] in b" \t\r\n":
            pos += 1
        if pos < length and data[pos] == ord("#"):
            while pos < length and data[pos] not in b"\r\n":
                pos += 1
            continue
        start = pos
        while pos < length and data[pos] not in b" \t\r\n":
            pos += 1
        if start == pos:
            raise ValueError("invalid PPM header")
        tokens.append(data[start:pos])

    if tokens[0] != b"P6":
        raise ValueError("expected P6 PPM data")
    width = int(tokens[1])
    height = int(tokens[2])
    maxval = int(tokens[3])
    if maxval != 255:
        raise ValueError(f"unsupported PPM maxval {maxval}")
    if pos < length and data[pos] in b" \t\r\n":
        pos += 1
    expected = width * height * 3
    pixels = memoryview(data)[pos : pos + expected]
    if len(pixels) != expected:
        raise ValueError("truncated PPM pixel data")
    return width, height, maxval, pixels


def avg_region(pixels: memoryview, width: int, x0: int, y0: int, x1: int, y1: int) -> Color:
    x0 = max(0, min(width, x0))
    x1 = max(0, min(width, x1))
    height = len(pixels) // (width * 3)
    y0 = max(0, min(height, y0))
    y1 = max(0, min(height, y1))
    if x1 <= x0 or y1 <= y0:
        return (0, 0, 0)

    r = g = b = count = 0
    row_stride = width * 3
    for y in range(y0, y1):
        row = y * row_stride
        for x in range(x0, x1):
            idx = row + x * 3
            r += pixels[idx]
            g += pixels[idx + 1]
            b += pixels[idx + 2]
            count += 1
    return (r // count, g // count, b // count)


def analyze_ppm(data: bytes, segments: int, border_px: int) -> dict:
    width, height, _, pixels = parse_ppm(data)
    border_px = max(1, min(border_px, width, height))
    avg = avg_region(pixels, width, 0, 0, width, height)

    top: list[Color] = []
    bottom: list[Color] = []
    left: list[Color] = []
    right: list[Color] = []

    for i in range(segments):
        x0 = round(i * width / segments)
        x1 = round((i + 1) * width / segments)
        y0 = round(i * height / segments)
        y1 = round((i + 1) * height / segments)
        top.append(avg_region(pixels, width, x0, 0, x1, border_px))
        bottom.append(avg_region(pixels, width, x0, height - border_px, x1, height))
        left.append(avg_region(pixels, width, 0, y0, border_px, y1))
        right.append(avg_region(pixels, width, width - border_px, y0, width, y1))

    return {
        "width": width,
        "height": height,
        "avg": avg,
        "border": {
            "top": top,
            "right": right,
            "bottom": bottom,
            "left": left,
        },
    }


def run_text(cmd: list[str], timeout: float = 1.0) -> Optional[str]:
    try:
        proc = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=timeout)
    except (FileNotFoundError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def focused_hyprland_monitor() -> Optional[str]:
    raw = run_text(["hyprctl", "monitors", "-j"], timeout=1.0)
    if not raw:
        return None
    try:
        monitors = json.loads(raw)
    except json.JSONDecodeError:
        return None
    focused = next((m for m in monitors if m.get("focused")), None)
    chosen = focused or (monitors[0] if monitors else None)
    return chosen.get("name") if chosen else None


@dataclass
class SharedState:
    lock: threading.Lock = field(default_factory=threading.Lock)
    video: Optional[dict] = None
    audio: dict = field(default_factory=lambda: {"level": 0.0, "peak": 0.0, "source": "none"})
    notifications: dict = field(default_factory=lambda: {"active": 0, "recent": 0, "source": "none"})
    errors: dict = field(default_factory=dict)

    def set_error(self, key: str, value: str) -> None:
        with self.lock:
            self.errors[key] = value

    def clear_error(self, key: str) -> None:
        with self.lock:
            self.errors.pop(key, None)


class VideoSampler(threading.Thread):
    def __init__(
        self,
        state: SharedState,
        stop: threading.Event,
        fps: float,
        monitor: str,
        scale: Optional[float],
        segments: int,
        border_source_px: int,
    ) -> None:
        super().__init__(daemon=True)
        self.state = state
        self.stop = stop
        self.interval = 1.0 / fps
        self.monitor = monitor
        self.scale = scale
        self.segments = segments
        self.border_source_px = border_source_px

    def capture(self) -> bytes:
        cmd = ["grim", "-t", "ppm"]
        if self.scale is not None:
            cmd += ["-s", f"{self.scale:g}"]
        if self.monitor != "all":
            output = self.monitor
            if output == "focused":
                output = focused_hyprland_monitor()
                if output is None:
                    raise RuntimeError("focused monitor unavailable from hyprctl; use --monitor all or a specific output")
            cmd += ["-o", output]
        cmd.append("-")
        proc = subprocess.run(cmd, check=False, capture_output=True, timeout=max(0.5, self.interval * 4))
        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", "replace").strip()
            raise RuntimeError(stderr or f"grim exited {proc.returncode}")
        return proc.stdout

    def run(self) -> None:
        while not self.stop.is_set():
            started = time.monotonic()
            try:
                data = self.capture()
                scale = self.scale if self.scale is not None else 1.0
                border_px = max(1, round(self.border_source_px * scale))
                sample = analyze_ppm(data, self.segments, border_px)
                sample["source"] = "grim"
                sample["captured_at"] = time.time()
                with self.state.lock:
                    self.state.video = sample
                self.state.clear_error("video")
            except Exception as exc:
                self.state.set_error("video", str(exc))
            self.stop.wait(max(0.0, self.interval - (time.monotonic() - started)))


class AudioSampler(threading.Thread):
    def __init__(
        self,
        state: SharedState,
        stop: threading.Event,
        fps: float,
        pcm_rate: int,
        latency_ms: int,
    ) -> None:
        super().__init__(daemon=True)
        self.state = state
        self.stop = stop
        self.interval = 1.0 / fps
        self.rate = pcm_rate
        self.latency_ms = latency_ms
        self.frames = max(1, round(self.rate / fps))
        self.bytes_per_read = self.frames * 2

    def publish_volume_fallback(self) -> None:
        out = run_text(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], timeout=0.5)
        match = re.search(r"Volume:\s+([0-9.]+)", out or "")
        level = float(match.group(1)) if match else 0.0
        muted = bool(out and "[MUTED]" in out)
        with self.state.lock:
            self.state.audio = {
                "level": 0.0 if muted else level,
                "peak": 0.0 if muted else level,
                "source": "wpctl-volume-fallback",
                "muted": muted,
            }

    def run(self) -> None:
        cmd = [
            "parecord",
            "--device=@DEFAULT_MONITOR@",
            "--raw",
            "--format=s16le",
            "--rate",
            str(self.rate),
            "--channels",
            "1",
            "--latency-msec",
            str(self.latency_ms),
            "--process-time-msec",
            str(max(1, self.latency_ms // 2)),
        ]
        proc = None
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            self.state.set_error("audio", "parecord not found")

        if not proc or not proc.stdout:
            while not self.stop.is_set():
                self.publish_volume_fallback()
                self.stop.wait(self.interval)
            return

        while not self.stop.is_set():
            data = proc.stdout.read(self.bytes_per_read)
            if len(data) < 2:
                self.state.set_error("audio", "parecord stopped; using volume fallback")
                self.publish_volume_fallback()
                self.stop.wait(self.interval)
                continue
            samples = struct.unpack(f"<{len(data) // 2}h", data[: len(data) - (len(data) % 2)])
            if not samples:
                continue
            square_sum = sum(s * s for s in samples)
            peak = max(abs(s) for s in samples) / 32768.0
            rms = math.sqrt(square_sum / len(samples)) / 32768.0
            with self.state.lock:
                self.state.audio = {"level": rms, "peak": peak, "source": "parecord-monitor-rms"}
            self.state.clear_error("audio")

        proc.terminate()


class NotificationSampler(threading.Thread):
    def __init__(self, state: SharedState, stop: threading.Event) -> None:
        super().__init__(daemon=True)
        self.state = state
        self.stop = stop
        self.recent = 0

    def mako_active_count(self) -> Optional[int]:
        raw = run_text(["makoctl", "list", "-j"], timeout=0.5)
        if raw is None:
            return None
        try:
            data = json.loads(raw or "[]")
        except json.JSONDecodeError:
            return None
        if isinstance(data, list):
            return len(data)
        if isinstance(data, dict):
            for key in ("data", "notifications"):
                if isinstance(data.get(key), list):
                    return len(data[key])
        return None

    def dbus_watch(self) -> None:
        cmd = ["dbus-monitor", "interface='org.freedesktop.Notifications',member='Notify'"]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        except FileNotFoundError:
            self.state.set_error("notifications", "dbus-monitor not found")
            return
        if not proc.stdout:
            return
        for line in proc.stdout:
            if self.stop.is_set():
                proc.terminate()
                return
            if "member=Notify" in line:
                self.recent += 1

    def run(self) -> None:
        watcher = threading.Thread(target=self.dbus_watch, daemon=True)
        watcher.start()
        while not self.stop.is_set():
            active = self.mako_active_count()
            with self.state.lock:
                self.state.notifications = {
                    "active": active if active is not None else 0,
                    "recent": self.recent,
                    "source": "makoctl+dbus-monitor" if active is not None else "dbus-monitor",
                }
            if active is not None:
                self.state.clear_error("notifications")
            self.stop.wait(0.5)


def color_to_json(value: Optional[Color]) -> Optional[list[int]]:
    if value is None:
        return None
    return [clamp_u8(value[0]), clamp_u8(value[1]), clamp_u8(value[2])]


def video_to_json(video: Optional[dict]) -> Optional[dict]:
    if not video:
        return None
    border = video["border"]
    return {
        "source": video.get("source"),
        "captured_at": video.get("captured_at"),
        "width": video["width"],
        "height": video["height"],
        "avg": color_to_json(video["avg"]),
        "border": {
            edge: [color_to_json(c) for c in border[edge]]
            for edge in ("top", "right", "bottom", "left")
        },
    }


def stream_payload(state: SharedState) -> dict:
    return {
        "ts": time.time(),
        "video": video_to_json(state.video),
        "audio": state.audio,
        "notifications": state.notifications,
        "errors": dict(state.errors),
    }


def serial_payload(payload: dict) -> dict:
    audio = payload.get("audio") or {}
    notifications = payload.get("notifications") or {}
    video = payload.get("video") or {}
    avg = video.get("avg") if isinstance(video, dict) else None
    return {
        "ts": payload["ts"],
        "video": {"avg": avg} if avg is not None else None,
        "audio": {
            "level": audio.get("level", 0.0),
            "peak": audio.get("peak", 0.0),
        },
        "notifications": {
            "active": notifications.get("active", 0),
            "recent": notifications.get("recent", 0),
        },
    }


class JsonLineOutput:
    def write(self, payload: dict) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass


class StdoutOutput(JsonLineOutput):
    def write(self, payload: dict) -> None:
        print(json.dumps(payload, separators=(",", ":")), flush=True)


class SerialOutput(JsonLineOutput):
    def __init__(self, path: str, baud: int) -> None:
        if baud not in BAUD_RATES:
            supported = ", ".join(str(rate) for rate in sorted(BAUD_RATES))
            raise ValueError(f"unsupported baud {baud}; supported: {supported}")
        self.path = path
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_SYNC)
        attrs = termios.tcgetattr(self.fd)
        attrs[0] = 0
        attrs[1] = 0
        attrs[2] = termios.CLOCAL | termios.CREAD | termios.CS8
        attrs[3] = 0
        attrs[4] = BAUD_RATES[baud]
        attrs[5] = BAUD_RATES[baud]
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        tty.setraw(self.fd)

    def write(self, payload: dict) -> None:
        line = json.dumps(serial_payload(payload), separators=(",", ":")).encode("utf-8") + b"\n"
        os.write(self.fd, line)

    def close(self) -> None:
        os.close(self.fd)


def initial_sources_ready(state: SharedState, args: argparse.Namespace) -> bool:
    with state.lock:
        errors = state.errors
        video_ready = args.no_video or state.video is not None or "video" in errors
        audio_ready = args.no_audio or state.audio.get("source") != "none" or "audio" in errors
        notifications_ready = (
            args.no_notifications
            or state.notifications.get("source") != "none"
            or "notifications" in errors
        )
    return video_ready and audio_ready and notifications_ready


def stream(args: argparse.Namespace) -> None:
    stop = threading.Event()
    state = SharedState()

    def handle_signal(_signum: int, _frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    threads: list[threading.Thread] = []
    if not args.no_video:
        threads.append(
            VideoSampler(
                state,
                stop,
                args.video_fps,
                args.monitor,
                args.grim_scale,
                args.segments,
                args.border_px,
            )
        )
    if not args.no_audio:
        threads.append(AudioSampler(state, stop, args.audio_fps, args.audio_pcm_rate, args.audio_latency_ms))
    if not args.no_notifications:
        threads.append(NotificationSampler(state, stop))

    for thread in threads:
        thread.start()

    startup_deadline = time.monotonic() + args.startup_timeout
    while time.monotonic() < startup_deadline and not initial_sources_ready(state, args):
        if stop.wait(0.02):
            break

    output: JsonLineOutput = SerialOutput(args.serial, args.baud) if args.serial else StdoutOutput()
    try:
        interval = 1.0 / args.fps
        while not stop.is_set():
            started = time.monotonic()
            with state.lock:
                payload = stream_payload(state)
            output.write(payload)
            if args.once:
                stop.set()
                break
            stop.wait(max(0.0, interval - (time.monotonic() - started)))
    finally:
        output.close()


def self_test() -> None:
    width = height = 4
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            pixels += bytes((x * 20, y * 30, 10))
    ppm = b"P6\n4 4\n255\n" + bytes(pixels)
    result = analyze_ppm(ppm, segments=2, border_px=1)
    assert result["width"] == 4
    assert result["height"] == 4
    assert result["avg"] == (30, 45, 10)
    assert len(result["border"]["top"]) == 2
    payload = {
        "ts": 1.0,
        "video": video_to_json(result),
        "audio": {"level": 0.05, "peak": 0.2, "source": "test"},
        "notifications": {"active": 1, "recent": 2, "source": "test"},
        "errors": {"ignored": "serial excludes this"},
    }
    encoded = json.dumps(serial_payload(payload), separators=(",", ":"))
    assert encoded == (
        '{"ts":1.0,"video":{"avg":[30,45,10]},"audio":{"level":0.05,"peak":0.2},'
        '"notifications":{"active":1,"recent":2}}'
    )
    assert len(encoded) < 160
    print("self-test ok")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Stream monitor color, audio level, and notification state as JSON lines."
    )
    parser.add_argument(
        "--sample-rate",
        type=float,
        default=None,
        help="set output, audio, and video samples per second unless individually overridden",
    )
    parser.add_argument("--fps", type=float, default=None, help="console/web stream samples per second")
    parser.add_argument("--audio-fps", type=float, default=None, help="audio level samples per second")
    parser.add_argument("--video-fps", type=float, default=None, help="screen samples per second")
    parser.add_argument("--audio-pcm-rate", type=int, default=48000, help="PCM audio capture rate in Hz")
    parser.add_argument("--audio-latency-ms", type=int, default=25, help="requested audio capture latency")
    parser.add_argument("--monitor", default="focused", help="Hyprland output name, focused, or all")
    parser.add_argument("--grim-scale", type=float, default=0.1, help="grim output scale factor")
    parser.add_argument("--segments", type=int, default=10, help="border samples per edge")
    parser.add_argument("--border-px", type=int, default=96, help="source pixels to average inward from each edge")
    parser.add_argument("--no-video", action="store_true", help="disable screen sampling")
    parser.add_argument("--no-audio", action="store_true", help="disable audio sampling")
    parser.add_argument("--no-notifications", action="store_true", help="disable notification sampling")
    parser.add_argument("--once", action="store_true", help="print one sample and exit")
    parser.add_argument("--serial", help="write newline-delimited JSON to this serial device instead of stdout")
    parser.add_argument("--baud", type=int, default=115200, help="serial baud rate when --serial is set")
    parser.add_argument("--startup-timeout", type=float, default=1.5, help="seconds to wait for initial samples")
    parser.add_argument("--self-test", action="store_true", help="run parser tests and exit")
    return parser


def resolve_rates(args: argparse.Namespace) -> None:
    base = args.sample_rate if args.sample_rate is not None else 10.0
    args.fps = args.fps if args.fps is not None else base
    args.audio_fps = args.audio_fps if args.audio_fps is not None else base
    args.video_fps = args.video_fps if args.video_fps is not None else base


def main() -> int:
    args = build_parser().parse_args()
    if args.self_test:
        self_test()
        return 0
    resolve_rates(args)
    if args.fps <= 0 or args.audio_fps <= 0 or args.video_fps <= 0:
        print("fps values must be positive", file=sys.stderr)
        return 2
    if args.audio_pcm_rate <= 0:
        print("audio PCM rate must be positive", file=sys.stderr)
        return 2
    if args.audio_latency_ms <= 0:
        print("audio latency must be positive", file=sys.stderr)
        return 2
    if args.segments <= 0:
        print("segments must be positive", file=sys.stderr)
        return 2
    try:
        stream(args)
    except OSError as exc:
        print(f"serial output failed: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
