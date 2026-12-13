"""
platform_mac.py — the parts of macOS the app talks to in-process.

Window levels and click-through, which app is in front, which keys are held,
starting at login, the App Store rating prompt and folders the sandbox lets us
keep. All of it is a handful of Objective-C messages, sent with ctypes
through the Objective-C runtime — no PyObjC, so nothing extra to bundle and
sign. Everything that needs a real macOS framework (screen capture,
recording, text recognition) is in the Swift helper instead; see
mac_helper.py.

Like platform_win.py, everything here degrades quietly: off macOS, or when a
call fails, functions return False / "" / "unavailable" and the callers fall
back.

Why the window levels matter
────────────────────────────
Qt gives an always-on-top window NSModalPanelWindowLevel (8). The menu bar
(24), the Dock (20) and full-screen apps sit above that, so a drawing layer at
8 could not be drawn on over the menu bar or a full-screen slideshow — and a
dialog at 8 would open *under* the drawing layer. So the drawing layer goes
to OVERLAY_LEVEL and every other window of the app one above it. Menus and
tooltips keep Qt's own levels (101 and 1000), which are higher still.

Native file dialogs are the exception: macOS shows them at the modal-panel
level, under everything of ours. lowered() takes our windows down to the
normal level for as long as one is open.
"""

from __future__ import annotations

import base64
import contextlib
import ctypes
import os
import platform
import sys
import time

IS_MAC = platform.system() == "Darwin"

OVERLAY_LEVEL = 26          # above the menu bar (24) and status items (25)
CHROME_LEVEL = 27           # the dock, dialogs and panels: above the drawing layer
NORMAL_LEVEL = 0

# NSWindowCollectionBehavior
CAN_JOIN_ALL_SPACES = 1 << 0
STATIONARY = 1 << 4
IGNORES_CYCLE = 1 << 6
FULL_SCREEN_AUXILIARY = 1 << 8

# Window titles the recorder keeps in the video (every other window of the
# app is left out — see helper/Sources/sap-helper/Recorder.swift).
OVERLAY_TITLE = "Screen Annotator Pro drawing layer"
CAMERA_TITLE = "Screen Annotator Pro camera"

c_void_p, c_bool, c_long, c_ulong, c_int = (ctypes.c_void_p, ctypes.c_bool,
                                            ctypes.c_long, ctypes.c_ulong,
                                            ctypes.c_int)

# ── The Objective-C runtime, through ctypes ──────────────────────────────────

_objc = None
_senders: dict = {}


def _runtime():
    global _objc
    if _objc is None:
        lib = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.A.dylib")
        lib.objc_getClass.restype = c_void_p
        lib.objc_getClass.argtypes = [ctypes.c_char_p]
        lib.sel_registerName.restype = c_void_p
        lib.sel_registerName.argtypes = [ctypes.c_char_p]
        # Classes only exist once their framework is loaded.
        for fw in ("AppKit", "ServiceManagement", "StoreKit"):
            try:
                ctypes.cdll.LoadLibrary(f"/System/Library/Frameworks/{fw}.framework/{fw}")
            except OSError:
                pass
        _objc = lib
    return _objc


def _send(restype, receiver, selector: str, *args, argtypes=()):
    """objc_msgSend with an exact prototype (arm64 has no varargs shortcut)."""
    if not receiver:
        return None
    lib = _runtime()
    key = (restype, tuple(argtypes))
    fn = _senders.get(key)
    if fn is None:
        proto = ctypes.CFUNCTYPE(restype, c_void_p, c_void_p, *argtypes)
        fn = proto(("objc_msgSend", lib))
        _senders[key] = fn
    return fn(receiver, lib.sel_registerName(selector.encode()), *args)


def _class(name: str):
    return _runtime().objc_getClass(name.encode())


def _nsstring(text: str):
    return _send(c_void_p, _class("NSString"), "stringWithUTF8String:",
                 text.encode("utf-8"), argtypes=(ctypes.c_char_p,))


def _pystring(nsstring) -> str:
    if not nsstring:
        return ""
    raw = _send(ctypes.c_char_p, nsstring, "UTF8String")
    return raw.decode("utf-8", "replace") if raw else ""


def _responds(obj, selector: str) -> bool:
    return bool(_send(c_bool, obj, "respondsToSelector:",
                      _runtime().sel_registerName(selector.encode()),
                      argtypes=(c_void_p,)))


def _app():
    return _send(c_void_p, _class("NSApplication"), "sharedApplication")


# ── Windows ──────────────────────────────────────────────────────────────────

def _cocoa() -> bool:
    from PySide6.QtGui import QGuiApplication
    return QGuiApplication.platformName() == "cocoa"


def ns_window(widget):
    """The NSWindow behind a top-level QWidget (None if it has none yet).
    Only on Qt's Cocoa platform: offscreen (the self-test, the tests) a
    window id is not an NSView, and messaging it would crash."""
    if not IS_MAC or widget is None or not _cocoa():
        return None
    try:
        view = int(widget.winId())
    except (RuntimeError, ValueError, TypeError):
        return None
    if not view:
        return None
    try:
        return _send(c_void_p, view, "window")
    except Exception:
        return None


def pin_window(widget, level: int) -> bool:
    """Put a window at `level`, on every Space (full-screen apps included),
    and keep it up while another app is active."""
    win = ns_window(widget)
    if not win:
        return False
    try:
        _send(None, win, "setLevel:", level, argtypes=(c_long,))
        behavior = CAN_JOIN_ALL_SPACES | FULL_SCREEN_AUXILIARY | IGNORES_CYCLE
        if level == OVERLAY_LEVEL:
            behavior |= STATIONARY          # not moved by Mission Control
        _send(None, win, "setCollectionBehavior:", behavior, argtypes=(c_ulong,))
        # Qt makes tool windows NSPanels, which vanish whenever another app is
        # in front — the dock would disappear the moment you click your slides.
        if _responds(win, "setHidesOnDeactivate:"):
            _send(None, win, "setHidesOnDeactivate:", False, argtypes=(c_bool,))
        if level == OVERLAY_LEVEL:
            _send(None, win, "setHasShadow:", False, argtypes=(c_bool,))
        return True
    except Exception:
        return False


def window_level(widget) -> int | None:
    win = ns_window(widget)
    if not win:
        return None
    try:
        return int(_send(c_long, win, "level"))
    except Exception:
        return None


def set_window_level(widget, level: int) -> bool:
    win = ns_window(widget)
    if not win:
        return False
    try:
        _send(None, win, "setLevel:", level, argtypes=(c_long,))
        return True
    except Exception:
        return False


def set_click_through(widget, on: bool) -> bool:
    """Mouse input passes through the window while it stays visible."""
    win = ns_window(widget)
    if not win:
        return False
    try:
        _send(None, win, "setIgnoresMouseEvents:", bool(on), argtypes=(c_bool,))
        return True
    except Exception:
        return False


def window_number(widget) -> int:
    """The window's id in the window server (CGWindowID)."""
    win = ns_window(widget)
    if not win:
        return 0
    try:
        return int(_send(c_long, win, "windowNumber"))
    except Exception:
        return 0


@contextlib.contextmanager
def lowered():
    """Our windows at the normal level while a native panel (open/save, the
    colour picker) is up, so it doesn't open underneath them."""
    if not IS_MAC:
        yield
        return
    from PySide6.QtWidgets import QApplication
    saved = []
    for w in QApplication.topLevelWidgets():
        if w.isVisible():
            level = window_level(w)
            if level is not None and level > NORMAL_LEVEL:
                saved.append((w, level))
                set_window_level(w, NORMAL_LEVEL)
    try:
        yield
    finally:
        for w, level in saved:
            try:
                if w.isVisible():
                    set_window_level(w, level)
            except RuntimeError:
                pass                        # closed meanwhile


# ── Which app is in front ────────────────────────────────────────────────────

def set_accessory() -> bool:
    """A menu-bar app: no Dock icon, no menu bar of its own. The bundle says
    so in Info.plist (LSUIElement); this does the same when run from source."""
    if not IS_MAC:
        return False
    try:
        return bool(_send(c_bool, _app(), "setActivationPolicy:", 1, argtypes=(c_long,)))
    except Exception:
        return False


def activate_app() -> bool:
    """Bring this app to the front, so the drawing layer gets the keyboard."""
    if not IS_MAC:
        return False
    try:
        _send(None, _app(), "activateIgnoringOtherApps:", True, argtypes=(c_bool,))
        return True
    except Exception:
        return False


def is_active() -> bool:
    if not IS_MAC:
        return False
    try:
        return bool(_send(c_bool, _app(), "isActive"))
    except Exception:
        return False


def frontmost_pid() -> int:
    """The process id of the app in front (0 if unknown)."""
    if not IS_MAC:
        return 0
    try:
        ws = _send(c_void_p, _class("NSWorkspace"), "sharedWorkspace")
        app = _send(c_void_p, ws, "frontmostApplication")
        return int(_send(c_int, app, "processIdentifier") or 0) if app else 0
    except Exception:
        return 0


def activate_pid(pid: int) -> bool:
    """Hand the keyboard back to another app."""
    if not IS_MAC or not pid or pid == os.getpid():
        return False
    try:
        app = _send(c_void_p, _class("NSRunningApplication"),
                    "runningApplicationWithProcessIdentifier:", int(pid),
                    argtypes=(c_int,))
        if not app:
            return False
        # NSApplicationActivateAllWindows: every window of it, not just one.
        return bool(_send(c_bool, app, "activateWithOptions:", 1, argtypes=(c_ulong,)))
    except Exception:
        return False


# ── Keys and buttons ─────────────────────────────────────────────────────────
#
# Polled, like GetAsyncKeyState on Windows: nothing hooks the keyboard, and it
# only runs while a feature that needs it is on.

_cg = None
HID_STATE = 1                   # kCGEventSourceStateHIDSystemState
SESSION_STATE = 0               # kCGEventSourceStateCombinedSessionState

FLAG_SHIFT, FLAG_CONTROL, FLAG_OPTION, FLAG_COMMAND = 0x20000, 0x40000, 0x80000, 0x100000
# Device-dependent bits: which side the modifier is on.
RIGHT_MASKS = {"rcmd": 0x10, "ropt": 0x40, "rshift": 0x04, "rctrl": 0x2000}
RIGHT_KEYCODES = {"rcmd": 0x36, "ropt": 0x3D, "rshift": 0x3C, "rctrl": 0x3E}


def _coregraphics():
    global _cg
    if _cg is None:
        lib = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        lib.CGEventSourceFlagsState.restype = ctypes.c_uint64
        lib.CGEventSourceFlagsState.argtypes = [ctypes.c_int32]
        lib.CGEventSourceKeyState.restype = ctypes.c_bool
        lib.CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_uint16]
        lib.CGEventSourceButtonState.restype = ctypes.c_bool
        lib.CGEventSourceButtonState.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        _cg = lib
    return _cg


def modifier_flags() -> int:
    if not IS_MAC:
        return 0
    try:
        return int(_coregraphics().CGEventSourceFlagsState(HID_STATE))
    except Exception:
        return 0


def modifier_down(name: str) -> bool:
    """Whether a right-hand modifier ("rcmd", "ropt", "rshift", "rctrl") is
    held — for "hold a key to draw"."""
    mask = RIGHT_MASKS.get(name)
    if mask is None or not IS_MAC:
        return False
    if modifier_flags() & mask:
        return True
    try:
        return bool(_coregraphics().CGEventSourceKeyState(HID_STATE, RIGHT_KEYCODES[name]))
    except Exception:
        return False


def left_button_down() -> bool:
    if not IS_MAC:
        return False
    try:
        return bool(_coregraphics().CGEventSourceButtonState(SESSION_STATE, 0))
    except Exception:
        return False


# Windows virtual-key codes (what annotate.keys_pressed() thinks in) → Mac
# key codes (ANSI positions).
VK_TO_MAC: dict[int, int] = {}
for _code, _ch in enumerate("ASDFHGZXCV"):
    VK_TO_MAC[ord(_ch)] = _code                                  # 0x00–0x09
VK_TO_MAC.update({ord("B"): 0x0B, ord("Q"): 0x0C, ord("W"): 0x0D, ord("E"): 0x0E,
                  ord("R"): 0x0F, ord("Y"): 0x10, ord("T"): 0x11, ord("O"): 0x1F,
                  ord("U"): 0x20, ord("I"): 0x22, ord("P"): 0x23, ord("L"): 0x25,
                  ord("J"): 0x26, ord("K"): 0x28, ord("N"): 0x2D, ord("M"): 0x2E})
VK_TO_MAC.update({ord("1"): 0x12, ord("2"): 0x13, ord("3"): 0x14, ord("4"): 0x15,
                  ord("6"): 0x16, ord("5"): 0x17, ord("9"): 0x19, ord("7"): 0x1A,
                  ord("8"): 0x1C, ord("0"): 0x1D})
VK_TO_MAC.update({
    0x08: 0x33, 0x09: 0x30, 0x0D: 0x24, 0x1B: 0x35, 0x20: 0x31,
    0x21: 0x74, 0x22: 0x79, 0x23: 0x77, 0x24: 0x73,
    0x25: 0x7B, 0x26: 0x7E, 0x27: 0x7C, 0x28: 0x7D,
    0x2D: 0x72, 0x2E: 0x75,
    0xBA: 0x29, 0xBB: 0x18, 0xBC: 0x2B, 0xBD: 0x1B, 0xBE: 0x2F, 0xBF: 0x2C,
    0xC0: 0x32, 0xDB: 0x21, 0xDC: 0x2A, 0xDD: 0x1E, 0xDE: 0x27,
})
VK_TO_MAC.update(dict(zip(range(0x70, 0x84),                    # F1–F20
                          [0x7A, 0x78, 0x63, 0x76, 0x60, 0x61, 0x62, 0x64, 0x65,
                           0x6D, 0x67, 0x6F, 0x69, 0x6B, 0x71, 0x6A, 0x40, 0x4F,
                           0x50, 0x5A])))


def vk_down(vk: int) -> bool:
    """GetAsyncKeyState for a Windows virtual-key code, answered on a Mac.
    0x11 is Control, 0x12 Option and 0x5B Command."""
    if not IS_MAC:
        return False
    if vk in (0x10, 0x11, 0x12, 0x5B, 0x5C):
        flags = modifier_flags()
        return bool(flags & {0x10: FLAG_SHIFT, 0x11: FLAG_CONTROL, 0x12: FLAG_OPTION,
                             0x5B: FLAG_COMMAND, 0x5C: 0}[vk])
    code = VK_TO_MAC.get(vk)
    if code is None:
        return False
    try:
        return bool(_coregraphics().CGEventSourceKeyState(HID_STATE, code))
    except Exception:
        return False


# ── Start at login ───────────────────────────────────────────────────────────
# SMAppService.mainAppService: the app itself as a login item (macOS 13+).
# Same answers as platform_win.startup_status(): on, off, blocked (waiting
# for the user to allow it in System Settings) or unavailable (not running
# from the app bundle).

BLOCKED_MESSAGE = (
    "macOS is waiting for you to allow it: System Settings → General → "
    "Login Items & Extensions → turn on Screen Annotator Pro.")

_STATUS = {0: "off", 1: "on", 2: "blocked", 3: "unavailable"}


def _login_service():
    return _send(c_void_p, _class("SMAppService"), "mainAppService") if IS_MAC else None


def startup_status() -> str:
    if not is_packaged():
        return "unavailable"
    try:
        service = _login_service()
        if not service:
            return "unavailable"
        return _STATUS.get(int(_send(c_long, service, "status")), "unavailable")
    except Exception:
        return "unavailable"


def set_startup(enable: bool) -> tuple[bool, str]:
    current = startup_status()
    if current == "unavailable":
        return False, "Starting at login only works in the installed app."
    if (current == "on") == enable and current != "blocked":
        return True, ""
    try:
        service = _login_service()
        error = c_void_p(0)
        ok = _send(c_bool, service,
                   "registerAndReturnError:" if enable else "unregisterAndReturnError:",
                   ctypes.byref(error), argtypes=(ctypes.POINTER(c_void_p),))
    except Exception as e:
        return False, str(e)
    if ok:
        return True, ""
    if enable and startup_status() == "blocked":
        return False, BLOCKED_MESSAGE
    message = _pystring(_send(c_void_p, error.value, "localizedDescription")) \
        if error.value else ""
    return False, message or "macOS didn't accept the change."


def _boot_time() -> float:
    """When the Mac started (seconds since the epoch), 0 if unknown."""
    try:
        libc = ctypes.CDLL(None)

        class timeval(ctypes.Structure):
            _fields_ = [("tv_sec", ctypes.c_long), ("tv_usec", ctypes.c_int32)]
        tv = timeval()
        size = ctypes.c_size_t(ctypes.sizeof(tv))
        if libc.sysctlbyname(b"kern.boottime", ctypes.byref(tv), ctypes.byref(size),
                             None, 0) == 0:
            return float(tv.tv_sec)
    except Exception:
        pass
    return 0.0


def launched_at_startup() -> bool:
    """Started as a login item, so it should wait in the menu bar? macOS
    passes no flag, so: the login item is on and the Mac booted moments ago."""
    if startup_status() != "on":
        return False
    boot = _boot_time()
    return bool(boot) and time.time() - boot < 180


# ── The bundle and the sandbox ───────────────────────────────────────────────

def is_packaged() -> bool:
    """Running as the built .app (not from source)."""
    return IS_MAC and ".app/Contents/MacOS/" in os.path.abspath(sys.executable)


def in_sandbox() -> bool:
    return IS_MAC and bool(os.environ.get("APP_SANDBOX_CONTAINER_ID"))


def request_store_rating() -> bool:
    """The App Store's own "rate this app" prompt (macOS decides whether it
    actually appears, at most three times a year)."""
    if not (IS_MAC and is_packaged()):
        return False
    try:
        cls = _class("SKStoreReviewController")
        if not cls:
            return False
        _send(None, cls, "requestReview")
        return True
    except Exception:
        return False


# ── Folders the sandbox lets us keep ─────────────────────────────────────────
# In the App Store build the app can write to a folder you picked only until
# it quits — unless it keeps a security-scoped bookmark and opens it again at
# the next start. Movies and Pictures need none of this (entitlements).

BOOKMARK_CREATE = 1 << 11        # NSURLBookmarkCreationWithSecurityScope
BOOKMARK_RESOLVE = 1 << 10       # NSURLBookmarkResolutionWithSecurityScope
_open_folders: list = []


def bookmark_folder(path: str) -> str:
    """A bookmark (base64) that reopens `path` at the next start, or ""."""
    if not IS_MAC or not path:
        return ""
    try:
        url = _send(c_void_p, _class("NSURL"), "fileURLWithPath:", _nsstring(path),
                    argtypes=(c_void_p,))
        data = _send(c_void_p, url,
                     "bookmarkDataWithOptions:includingResourceValuesForKeys:"
                     "relativeToURL:error:",
                     BOOKMARK_CREATE, None, None, None,
                     argtypes=(c_ulong, c_void_p, c_void_p, c_void_p))
        if not data:
            return ""
        length = int(_send(c_ulong, data, "length"))
        pointer = _send(c_void_p, data, "bytes")
        return base64.b64encode(ctypes.string_at(pointer, length)).decode("ascii")
    except Exception:
        return ""


def open_bookmark(encoded: str) -> str:
    """Reopen a bookmarked folder; its path, or "" if it can't be had."""
    if not IS_MAC or not encoded:
        return ""
    try:
        raw = base64.b64decode(encoded)
        buffer = ctypes.create_string_buffer(raw, len(raw))
        data = _send(c_void_p, _class("NSData"), "dataWithBytes:length:",
                     buffer, len(raw), argtypes=(c_void_p, c_ulong))
        stale = ctypes.c_bool(False)
        url = _send(c_void_p, _class("NSURL"),
                    "URLByResolvingBookmarkData:options:relativeToURL:"
                    "bookmarkDataIsStale:error:",
                    data, BOOKMARK_RESOLVE, None, ctypes.byref(stale), None,
                    argtypes=(c_void_p, c_ulong, c_void_p,
                              ctypes.POINTER(ctypes.c_bool), c_void_p))
        if not url:
            return ""
        _send(c_void_p, url, "retain")          # held for the whole session
        _send(c_bool, url, "startAccessingSecurityScopedResource")
        _open_folders.append(url)
        return _pystring(_send(c_void_p, url, "path"))
    except Exception:
        return ""


# ── System Settings ──────────────────────────────────────────────────────────

SETTINGS_PANES = {
    "screen": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
    "mic": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
    "camera": "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera",
    "input": "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent",
    "login": "x-apple.systempreferences:com.apple.LoginItems-Settings.extension",
}


def open_settings(kind: str) -> bool:
    url = SETTINGS_PANES.get(kind)
    if not url:
        return False
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    return QDesktopServices.openUrl(QUrl(url))
