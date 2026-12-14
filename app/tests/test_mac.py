"""The Mac port's logic — the parts that can be checked on any OS.

What only a Mac can answer (window levels, Carbon hot keys, ScreenCaptureKit,
Vision) is checked by the `--self-test` of the built app on the macOS runner,
and by test_mac_only below when the suite itself runs on a Mac."""
import os
import sys

import pytest

import hotkeys as H
import video_recorder as VR

ON_MAC = sys.platform == "darwin"


# ── shortcuts ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("stored, shown", [
    ("<cmd>+<shift>+a", "⌃⇧A"),             # Qt's Meta is the Control key
    ("<ctrl>+<alt>+r", "⌥⌘R"),              # …and its Ctrl is ⌘
    ("<ctrl>+<alt>+<shift>+<cmd>+s", "⌃⌥⇧⌘S"),
    ("<cmd>+<f5>", "⌃F5"),
    ("<ctrl>+<space>", "⌘Space"),
    ("<ctrl>+<left>", "⌘←"),
    ("<shift>+<f9>", "⇧F9"),
])
def test_mac_display(stored, shown):
    assert H.display(stored, mac=True) == shown


def test_mac_carbon_modifiers():
    assert H.mac_modifiers({"ctrl"}) == H.CMD_KEY
    assert H.mac_modifiers({"cmd"}) == H.CONTROL_KEY
    assert H.mac_modifiers({"alt", "shift"}) == H.OPTION_KEY | H.SHIFT_KEY


def test_every_shortcut_key_has_a_mac_key_code():
    keys = set("abcdefghijklmnopqrstuvwxyz0123456789") | {
        k for k in H.NAMED_KEYS if not (k.startswith("f") and int(k[1:]) > 20)}
    missing = sorted(k for k in keys if k not in H.MAC_KEYCODES)
    assert not missing
    assert len(set(H.MAC_KEYCODES[c] for c in "abcdefghijklmnopqrstuvwxyz")) == 26


def test_mac_default_shortcuts_are_valid(monkeypatch):
    monkeypatch.setattr(H, "IS_MAC", True)
    for combo in ("<shift>+<cmd>+a", "<shift>+<cmd>+h", "<shift>+<cmd>+t",
                  "<shift>+<cmd>+r", "<shift>+<cmd>+s"):
        assert H.problem(combo) == "", combo
        assert H.parse(combo)[1] in H.MAC_KEYCODES
    assert "⌘" in H.problem("<shift>+a")
    assert H.problem("<cmd>+<f24>") != ""          # no F24 on a Mac keyboard


# ── video ────────────────────────────────────────────────────────────────────

def test_mac_exports_use_videotoolbox_not_x264():
    trim = VR.trim_command("ffmpeg", "in.mp4", "out.mp4", 1, 3, size=(1920, 1080),
                           mac=True)
    mp4 = VR.convert_command("ffmpeg", "in.mp4", "out.mp4", "mp4", width=1280,
                             size=(2560, 1440), mac=True)
    for cmd in (trim, mp4):
        assert "h264_videotoolbox" in cmd and "libx264" not in cmd
        assert "-crf" not in cmd and "-q:v" not in cmd
        assert int(cmd[cmd.index("-b:v") + 1]) >= 1_000_000
    # scaled down to 1280 wide → bitrate for 1280×720, not the source size
    assert int(mp4[mp4.index("-b:v") + 1]) == VR.gpu_bitrate(1280, 720, 30, "small")
    webm = VR.convert_command("ffmpeg", "in.mp4", "out.webm", "webm", mac=True)
    assert "libvpx-vp9" in webm and "libopus" in webm


def test_avfoundation_listing():
    listing = """
[AVFoundation indev @ 0x7f8] AVFoundation video devices:
[AVFoundation indev @ 0x7f8] [0] FaceTime HD Camera
[AVFoundation indev @ 0x7f8] [1] Anel's iPhone Camera
[AVFoundation indev @ 0x7f8] [2] Capture screen 0
[AVFoundation indev @ 0x7f8] AVFoundation audio devices:
[AVFoundation indev @ 0x7f8] [0] MacBook Pro Microphone
[in#0 @ 0x600] Error opening input: Input/output error
"""
    assert VR.parse_avfoundation_devices(listing) == [
        "FaceTime HD Camera", "Anel's iPhone Camera"]
    assert VR.parse_avfoundation_devices(listing, "audio") == ["MacBook Pro Microphone"]


def test_two_audio_tracks_are_mixed():
    import mac_helper
    cmd = mac_helper.mix_tracks_command("ffmpeg", "a.mp4", "b.mp4")
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "[0:a:0][0:a:1]amix=inputs=2" in graph
    assert cmd[cmd.index("-c:v") + 1] == "copy"


# ── platform_mac, off a Mac ──────────────────────────────────────────────────

def test_platform_mac_is_harmless_elsewhere(qapp):
    import platform_mac as PM
    if ON_MAC:
        pytest.skip("checks the fallbacks off a Mac")
    assert PM.startup_status() == "unavailable"
    assert PM.set_startup(True)[0] is False
    assert not PM.is_packaged()
    assert PM.frontmost_pid() == 0
    assert not PM.modifier_down("rcmd")
    assert PM.bookmark_folder("/tmp") == ""
    with PM.lowered():
        pass


def test_vk_table_covers_what_the_presenter_reads():
    import platform_mac as PM
    for vk in list(range(0x41, 0x5B)) + list(range(0x30, 0x3A)) + [
            0x0D, 0x1B, 0x20, 0x08, 0x09, 0x25, 0x26, 0x27, 0x28, 0x70, 0x7B]:
        assert vk in PM.VK_TO_MAC, hex(vk)


def test_helper_is_found_through_the_environment(tmp_path, monkeypatch):
    import mac_helper
    exe = tmp_path / "sap-helper"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    monkeypatch.setenv(mac_helper.HELPER_ENV, str(exe))
    assert mac_helper.helper_path() == str(exe)


# ── the app, as a Mac ────────────────────────────────────────────────────────

def test_mac_guide_names_no_windows_things(A):
    text = " ".join(t + " " + b for _topic, rows in A.HelpDialog.GUIDE_MAC
                    for t, b in rows)
    for word in ("Ctrl", "Windows", "tray", "Recycle", " PC", "Win+", "PrtSc"):
        assert word not in text, word


def test_mac_defaults(A):
    if not ON_MAC:
        pytest.skip("defaults are picked at import time")
    assert A._DEFAULT_SETTINGS["hotkey"] == "<shift>+<cmd>+a"
    for key in ("hotkey", "visibility_hotkey", "ocr_hotkey", "rec_hotkey",
                "screenshot_hotkey"):
        combo = A._DEFAULT_SETTINGS[key]
        assert H.canonical(combo) == combo, key       # stored the way the app writes it
    assert A._DEFAULT_SETTINGS["rec_area"] == "screen"


@pytest.mark.skipif(not ON_MAC, reason="needs macOS")
def test_mac_only(qapp):
    """On the macOS runner: the Objective-C and Carbon plumbing loads."""
    import platform_mac as PM
    assert PM.startup_status() in ("on", "off", "blocked", "unavailable")
    assert PM.frontmost_pid() >= 0
    PM.modifier_flags()
    hk = H._CarbonBackend()
    assert hk.apply({}) == {}
    hk.stop()


def test_mac_first_run_asks_before_the_tips(A, overlay, monkeypatch):
    """The permission explanation and the welcome tips both opened at start
    and the tip covered the dialog's buttons: one after the other now."""
    order = []
    monkeypatch.setattr(A.mac_helper, "available", lambda: True)
    monkeypatch.setattr(A.mac_helper, "permissions", lambda: {"screen": False})
    monkeypatch.setattr(A.ConfirmDialog, "exec", lambda self: order.append("dialog") or 0)
    overlay.settings.set("mac_permission_asked", False)
    A._first_run_mac(overlay, then=lambda: order.append("tips"))
    assert order == ["dialog", "tips"]
    A._first_run_mac(overlay, then=lambda: order.append("tips"))     # once only
    assert order == ["dialog", "tips", "tips"]
    # Allowed already (the helper says True, not "granted"): no dialog at all
    overlay.settings.set("mac_permission_asked", False)
    monkeypatch.setattr(A.mac_helper, "permissions", lambda: {"screen": True})
    A._first_run_mac(overlay, then=lambda: order.append("tips"))
    assert order == ["dialog", "tips", "tips", "tips"]


def test_dock_shrinks_to_fit_a_narrow_screen(A, overlay, monkeypatch):
    """The dock ran off the right edge of a narrow screen, Record and Settings
    out of reach: on a Mac it is ~1530 px at 78 %, wider than a MacBook Air's
    default 1470, and a MacBook at "Larger Text" is 1280 wide."""
    import dock_toolbar as D
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QApplication

    class Narrow:
        def availableGeometry(self):
            return QRect(0, 25, 1280, 800)

        def geometry(self):
            return QRect(0, 0, 1280, 832)

    dock = overlay.toolbar
    try:
        D.set_dock_scale(0.78)
        dock.apply_scale(0.78)
        assert dock.sizeHint().width() > 1280 - 24             # too wide as it is
        monkeypatch.setattr(QApplication, "primaryScreen", staticmethod(lambda: Narrow()))
        scale = dock.fit_to_screen()
        assert D.FIT_MIN_SCALE <= scale < 0.78
        assert dock.sizeHint().width() <= 1280 - 24
        assert overlay.settings.get("dock_scale") == 0.78      # the choice is kept
        assert dock._tool_btns and dock._rec_btn is not None   # rebuilt whole
    finally:
        D.set_dock_scale(0.78)


def test_small_files_say_kb_not_zero_mb(A, tmp_path):
    f = tmp_path / "clip.mp4"
    f.write_bytes(b"x" * 4800)
    assert A.file_size_text(f) == "5 KB"
    f.write_bytes(b"x" * (3 * 1024 * 1024 + 300_000))
    assert A.file_size_text(f) == "3.3 MB"
