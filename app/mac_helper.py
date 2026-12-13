"""
mac_helper.py — the app's line to sap-helper, the Swift half of the Mac app.

sap-helper (helper/ in the repo, Contents/MacOS/sap-helper in the bundle)
does what needs a macOS framework: ScreenCaptureKit for screenshots and for
recording with the Mac's own sound, Vision for text recognition,
AVFoundation for microphones. It is started once, on first use, and spoken
to over its stdin/stdout — one JSON object per line, each request with an id
that comes back on its reply. Lines without an id are events (a recording
that stopped by itself); they arrive as the `event` signal.

`call()` blocks until the reply is in and may be used from any thread (the
OCR runs on a worker thread). The event signal is emitted from the reader
thread, so connect it to a QObject's method: Qt then delivers it on the GUI
thread.
"""

from __future__ import annotations

import itertools
import json
import os
import platform
import subprocess
import sys
import tempfile
import threading
import time

from PySide6.QtCore import QObject, QRect, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap

IS_MAC = platform.system() == "Darwin"
HELPER_ENV = "SCREEN_ANNOTATOR_HELPER"


class HelperError(RuntimeError):
    """A request the helper could not carry out. `permission` names the
    privacy setting that is missing ("screen", "mic", …), if that is why."""

    def __init__(self, message: str, permission: str | None = None):
        super().__init__(message)
        self.permission = permission


def helper_path() -> str | None:
    """Where sap-helper is: env override, next to the frozen app, or the
    Swift build output when run from source."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.environ.get(HELPER_ENV, "").strip(),
                  os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "sap-helper"),
                  os.path.join(here, "sap-helper")]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "sap-helper"))
    for build in ("release", "debug"):
        candidates.append(os.path.join(here, "..", "helper", ".build", build, "sap-helper"))
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return os.path.abspath(c)
    return None


class _Events(QObject):
    event = Signal(dict)


class Helper:
    def __init__(self):
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._pending: dict[int, list] = {}
        self._ids = itertools.count(1)
        self.events = _Events()
        self.event = self.events.event

    def available(self) -> bool:
        return IS_MAC and helper_path() is not None

    def _ensure(self):
        if self._proc is not None and self._proc.poll() is None:
            return
        path = helper_path()
        if not path:
            raise HelperError("This build is missing sap-helper, the part that "
                              "captures the screen.")
        self._proc = subprocess.Popen([path, "serve"], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      bufsize=0)
        threading.Thread(target=self._read, args=(self._proc,), daemon=True,
                         name="sap-helper-out").start()
        threading.Thread(target=self._drain, args=(self._proc,), daemon=True,
                         name="sap-helper-err").start()

    def _read(self, proc):
        for raw in iter(proc.stdout.readline, b""):
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            ident = message.get("id")
            if ident is not None:
                with self._lock:
                    slot = self._pending.pop(ident, None)
                if slot is not None:
                    slot[1] = message
                    slot[0].set()
            elif "event" in message:
                self._emit(message)
        with self._lock:
            pending, self._pending = self._pending, {}
        for slot in pending.values():
            slot[1] = {"ok": False, "error": "The screen helper stopped unexpectedly."}
            slot[0].set()
        self._emit({"event": "helper_exited"})

    def _emit(self, message: dict):
        try:
            self.event.emit(message)
        except RuntimeError:                # the app is shutting down
            pass

    @staticmethod
    def _drain(proc):
        for raw in iter(proc.stderr.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip()
            if line:
                print(f"sap-helper: {line}", file=sys.stderr)

    def call(self, cmd: str, timeout: float = 15.0, **args) -> dict:
        slot = [threading.Event(), None]
        with self._lock:
            self._ensure()
            ident = next(self._ids)
            self._pending[ident] = slot
            line = json.dumps({"id": ident, "cmd": cmd, **args}).encode("utf-8") + b"\n"
            try:
                self._proc.stdin.write(line)
                self._proc.stdin.flush()
            except OSError as e:
                self._pending.pop(ident, None)
                raise HelperError(f"The screen helper isn't running ({e}).")
        if not slot[0].wait(timeout):
            with self._lock:
                self._pending.pop(ident, None)
            raise HelperError(f"The screen helper didn't answer in time ({cmd}).")
        reply = slot[1] or {}
        if not reply.get("ok"):
            raise HelperError(reply.get("error") or f"{cmd} failed",
                              reply.get("permission"))
        return reply

    def stop(self, timeout: float = 20.0):
        """Close the helper. A recording still running is saved first — the
        helper finishes it when its stdin closes."""
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()


_helper: Helper | None = None


def helper() -> Helper:
    """The one helper (created on the GUI thread the first time)."""
    global _helper
    if _helper is None:
        _helper = Helper()
    return _helper


def available() -> bool:
    return IS_MAC and helper_path() is not None


# ── Screenshots ──────────────────────────────────────────────────────────────

last_error: HelperError | None = None


def grab(rect: QRect, keep_titles=()) -> QPixmap:
    """The screen inside `rect` (global points) without this app's own
    windows — except those titled in `keep_titles` — as a QPixmap in device
    pixels, tagged with the screen's scale like QScreen.grabWindow() does.
    A null pixmap if it can't be had; `last_error` says why."""
    global last_error
    fd, path = tempfile.mkstemp(prefix="sap-shot-", suffix=".raw")
    os.close(fd)
    try:
        reply = helper().call("shot", timeout=10,
                              rect=[rect.x(), rect.y(), rect.width(), rect.height()],
                              exclude_pid=os.getpid(), keep_titles=list(keep_titles),
                              out=path)
        with open(path, "rb") as f:
            data = f.read()
    except (HelperError, OSError) as e:
        last_error = e if isinstance(e, HelperError) else HelperError(str(e))
        return QPixmap()
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    last_error = None
    width, height = int(reply["width"]), int(reply["height"])
    stride = int(reply["bytes_per_row"])
    if len(data) < stride * height:
        last_error = HelperError("The screen capture came back incomplete.")
        return QPixmap()
    image = QImage(data, width, height, stride,
                   QImage.Format.Format_ARGB32_Premultiplied).copy()
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(float(reply.get("scale") or 1.0))
    return pixmap


def permission_message() -> str:
    """What to tell the user after a failed grab."""
    if last_error is None:
        return "The screen couldn't be read."
    return str(last_error)


# ── Windows to record ────────────────────────────────────────────────────────

def list_windows() -> list[tuple[int, str, QRect]]:
    """(pid, title, frame) of the app windows on screen, front to back —
    the same shape as video_recorder.list_windows() gives on Windows."""
    try:
        reply = helper().call("windows", timeout=5, exclude_pid=os.getpid())
    except HelperError:
        return []
    return [(int(w["pid"]), w.get("title") or "",
             QRect(round(w["x"]), round(w["y"]), round(w["w"]), round(w["h"])))
            for w in reply.get("windows", [])]


def microphones() -> list[dict]:
    try:
        return helper().call("mics", timeout=5).get("mics", [])
    except HelperError:
        return []


def permissions() -> dict:
    try:
        return helper().call("permissions", timeout=5)
    except HelperError:
        return {}


def request_permission(kind: str, timeout: float = 120.0) -> bool:
    try:
        return bool(helper().call("request", timeout=timeout, kind=kind).get("granted"))
    except HelperError:
        return False


# ── Recording ────────────────────────────────────────────────────────────────

def mix_tracks_command(ffmpeg: str, src: str, dst: str) -> list[str]:
    """The Mac's sound and the microphone come out of the helper as two
    audio tracks; most players only play the first one. One track, both mixed,
    the picture copied as it is."""
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", src,
            "-filter_complex",
            "[0:a:0][0:a:1]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", dst]


class MacRecorder(QObject):
    """Recording on the Mac: ScreenCaptureKit captures, the Mac's own encoder
    writes the MP4, all inside sap-helper. Same signals as ScreenRecorder and
    HardwareRecorder in video_recorder.py, so RecordingController drives all
    three the same way.

    The drawing layer is captured as it is on screen, so the marks are in the
    video; every other window of the app is left out by the helper."""

    started = Signal(str)
    tick = Signal(float)
    finishing = Signal()
    finished = Signal(str)
    failed = Signal(str)
    permission_missing = Signal(str, str)      # (kind, message)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active = False
        self.paused = False
        self._path = ""
        self._t0 = 0.0
        self._banked = 0.0
        self._clock = QTimer(self)
        self._clock.setInterval(200)
        self._clock.timeout.connect(lambda: self.tick.emit(self.elapsed()))
        self._connected = False

    def _connect(self):
        if not self._connected:
            helper().event.connect(self._on_event)
            self._connected = True

    def start(self, config, region: QRect, *, system_audio: bool,
              keep_titles=()) -> bool:
        if self.active:
            return False
        self._connect()
        try:
            path = config.new_path()
        except OSError as e:
            self.failed.emit(f"Recordings can't be written to {config.out_dir}\n\n{e}")
            return False
        try:
            helper().call(
                "rec_start", timeout=30,
                rect=[region.x(), region.y(), region.width(), region.height()],
                fps=int(config.fps), quality=config.quality, cursor=bool(config.cursor),
                system_audio=bool(system_audio), mic=bool(config.audio),
                mic_name=config.audio_device or "",
                exclude_pid=os.getpid(), keep_titles=list(keep_titles), out=path)
        except HelperError as e:
            if e.permission:
                self.permission_missing.emit(e.permission, str(e))
            self.failed.emit(str(e))
            return False
        self._path = path
        self.active, self.paused = True, False
        self._t0, self._banked = time.perf_counter(), 0.0
        self._clock.start()
        self.started.emit(path)
        return True

    def elapsed(self) -> float:
        if not self._t0:
            return 0.0
        running = 0.0 if self.paused else time.perf_counter() - self._t0
        return max(0.0, self._banked + running)

    def pause(self, on: bool):
        if not self.active or on == self.paused:
            return
        try:
            helper().call("rec_pause" if on else "rec_resume", timeout=5)
        except HelperError:
            return
        if on:
            self._banked += time.perf_counter() - self._t0
        else:
            self._t0 = time.perf_counter()
        self.paused = on

    def stop(self):
        if not self.active:
            return
        if not self.paused:
            self._banked += time.perf_counter() - self._t0
        self.active, self.paused = False, True
        self._clock.stop()
        self.finishing.emit()
        threading.Thread(target=self._close_out, daemon=True, name="mac-rec-finish").start()

    def _close_out(self):
        try:
            reply = helper().call("rec_stop", timeout=120)
        except HelperError as e:
            self._emit(self.failed, str(e))
            return
        self._deliver(reply)

    def _deliver(self, reply: dict):
        path = reply.get("path") or self._path
        if int(reply.get("audio_tracks") or 0) >= 2:
            error = self._mix(path)
            if error:
                print(f"mixing the two audio tracks failed: {error}", file=sys.stderr)
        self._emit(self.finished, path)

    @staticmethod
    def _mix(path: str) -> str:
        from video_recorder import find_ffmpeg
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            return "no ffmpeg"
        tmp = os.path.splitext(path)[0] + ".mixing.mp4"
        try:
            out = subprocess.run(mix_tracks_command(ffmpeg, path, tmp),
                                 capture_output=True, text=True, timeout=600)
            if out.returncode != 0:
                return (out.stderr or "").strip()[-300:] or "ffmpeg failed"
            os.replace(tmp, path)
            return ""
        except (OSError, subprocess.TimeoutExpired) as e:
            return str(e)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def cancel(self):
        if not self.active:
            return
        self.active = False
        self._clock.stop()
        try:
            helper().call("rec_cancel", timeout=20)
        except HelperError:
            pass

    @staticmethod
    def _emit(signal, arg):
        try:
            signal.emit(arg)
        except RuntimeError:
            pass

    def _on_event(self, message: dict):
        kind = message.get("event")
        if kind == "rec_error" and self.active:
            self.active = False
            self._clock.stop()
            try:
                helper().call("rec_cancel", timeout=20)
            except HelperError:
                pass
            if message.get("permission"):
                self.permission_missing.emit(message["permission"], message.get("error", ""))
            self.failed.emit(message.get("error") or "The recording stopped.")
        elif kind == "rec_saved" and self.active:
            # Stopped from the menu bar (or the display went away): the take is
            # on disk; finish it like an ordinary stop.
            self.active, self.paused = False, True
            self._clock.stop()
            self.finishing.emit()
            threading.Thread(target=self._deliver, args=(message,), daemon=True,
                             name="mac-rec-saved").start()
        elif kind == "helper_exited" and self.active:
            self.active = False
            self._clock.stop()
            self.failed.emit("The screen helper stopped unexpectedly, so the "
                             "recording ended.")
