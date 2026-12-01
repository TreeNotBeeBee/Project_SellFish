"""Exercise background activation, rapid UIA tab changes and repeated eyedropper sessions on an idle desktop."""
import argparse
import ctypes
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import win32api
import win32con as wc
import win32gui as gui
import win32process
from pywinauto import keyboard

from mini_toolbar_smoke import choose_item, controller, field, tab
from ui_smoke import wait
from window_picker_smoke import checked_click, escape


def notifications(panel_hwnd):
    helpers = []
    panel_thread = win32process.GetWindowThreadProcessId(panel_hwnd)

    def collect(hwnd, _):
        if (gui.GetClassName(hwnd) == "OimeTsfNotifyWindow" and
                win32process.GetWindowThreadProcessId(hwnd) == panel_thread and
                gui.GetWindowLong(hwnd, wc.GWL_STYLE) & (wc.WS_CHILD | wc.WS_VISIBLE) == wc.WS_CHILD):
            helpers.append(hwnd)

    gui.EnumChildWindows(panel_hwnd, collect, None)
    return helpers


def reproduce_ime_layout(panel_hwnd, bridge, helper):
    # Recreate the observed parent relationship in this disposable panel only. A real IME
    # sometimes creates its helper directly under the panel and would otherwise skip the regression.
    input_site = gui.FindWindowEx(bridge, 0, "InputSiteWindowClass", None)
    assert input_site and gui.IsChild(panel_hwnd, input_site) and gui.IsChild(panel_hwnd, helper)
    gui.SetParent(helper, input_site)
    flags = wc.SWP_NOSIZE | wc.SWP_NOMOVE | wc.SWP_NOZORDER | wc.SWP_NOACTIVATE | wc.SWP_FRAMECHANGED
    gui.SetWindowPos(panel_hwnd, 0, 0, 0, 0, 0, flags)
    wait(lambda: gui.IsWindow(bridge) and gui.IsWindow(helper) and gui.GetParent(helper) == panel_hwnd,
         "original WinUI content and IME notification windows survive the affected layout")


def exercise(exe, profile, title, cycles, require_ime):
    target = gui.FindWindow(title, title)
    palette = gui.FindWindow(title, title + "-palette")
    with controller(exe, profile) as panel:
        hwnd = panel.handle
        left, top, right, bottom = win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd))["Work"]
        x = right - 310 if panel.rectangle().mid_point().x < (left + right) / 2 else left + 12
        y = (top + bottom) // 2
        flags = wc.SWP_NOSIZE | wc.SWP_NOACTIVATE
        gui.SetWindowPos(target, wc.HWND_TOPMOST, x, y, 0, 0, flags)
        gui.SetWindowPos(palette, wc.HWND_TOPMOST, x, y - 55, 0, 0, flags)
        original_target_style = gui.GetWindowLong(target, wc.GWL_EXSTYLE)
        point = gui.ClientToScreen(palette, (8, 8))
        # A real background-to-foreground transition allows the installed text service to create its helper.
        checked_click(gui.ClientToScreen(target, (30, 30)), target)
        tab(panel, "AdvancedTab")
        assert not field(panel, "KeyEyedropper").is_enabled()
        tab(panel, "BasicTab")
        choose_item(panel, field(panel, "TargetBox"), title + " ")
        tab(panel, "AdvancedTab")
        button = field(panel, "KeyEyedropper")
        wait(button.is_enabled, "target bound")
        panel.set_focus()
        bridge = gui.FindWindowEx(hwnd, 0, "Microsoft.UI.Content.DesktopChildSiteBridge", None)
        assert bridge
        seen_ime = False
        windows_10 = sys.getwindowsversion().build < 22000
        original = gui.GetWindowRect(hwnd)
        dx = 1 if original[2] < right else -1
        for turn in range(cycles):
            button.iface_invoke.Invoke()
            wait(lambda: button.window_text() == "完成取色", "picker ready")
            action = turn % 4
            if action == 0:
                assert win32process.GetWindowThreadProcessId(gui.GetForegroundWindow())[1] == panel.element_info.process_id
                escape()
            elif action == 1:
                tab(panel, "BasicTab")
                tab(panel, "AdvancedTab")
            elif action == 2:
                tab(panel, "ShortcutsTab")
                tab(panel, "SettingsTab")
                tab(panel, "AdvancedTab")
            else:
                checked_click(point, palette)
                field(panel, "KeyRow.1.Color")
                checked_click(point, palette)
                button.iface_invoke.Invoke()
            wait(lambda: button.window_text() == "吸管添加", "picker finished")
            # WinUI validates the native subtree on a window-position change. Check the
            # original content window as well as the process, which can outlive a blank panel.
            gui.SetWindowPos(hwnd, 0, original[0] + (dx if turn % 2 == 0 else 0), original[1], 0, 0, flags | wc.SWP_NOZORDER)
            assert gui.IsWindow(bridge) and gui.GetParent(bridge) == hwnd, "panel lost its WinUI content window"
            helpers = notifications(hwnd)
            if windows_10 and require_ime and helpers and not seen_ime:
                reproduce_ime_layout(hwnd, bridge, helpers[0])
            seen_ime |= bool(helpers)
            if windows_10:
                assert all(not gui.IsChild(bridge, helper) for helper in helpers), "IME helper still nested in WinUI"
            if action == 3:
                panel.set_focus()
        if require_ime:
            assert seen_ime, "the installed Doubao input service was not exercised"
        edit = field(panel, "KeyRow.1.Range")
        edit.set_focus()
        assert win32process.GetWindowThreadProcessId(gui.GetForegroundWindow())[1] == panel.element_info.process_id
        keyboard.send_keys("^a16")
        wait(lambda: edit.get_value() == "16", "numeric keyboard input after repeated navigation")
        button.iface_invoke.Invoke()
        wait(lambda: button.window_text() == "完成取色", "close while the picker is active")
    assert gui.IsWindowVisible(target) and gui.GetWindowLong(target, wc.GWL_EXSTYLE) == original_target_style
    print(f"PASS {cycles} picker sessions, clean exit and target restored, Doubao helper observed={seen_ime}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--cycles", default=24, type=int)
    parser.add_argument("--require-ime", action="store_true", help="require a real Doubao IME notification window")
    args = parser.parse_args()
    if args.cycles < 4:
        parser.error("--cycles must be at least 4")
    ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    title = "0001-PickerCycle-" + uuid.uuid4().hex[:7]
    cursor, foreground = gui.GetCursorPos(), gui.GetForegroundWindow()
    source = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("advanced_ui_smoke.py")), "--target", title])
    try:
        wait(lambda: gui.FindWindow(title, title + "-palette"), "disposable windows ready")
        with tempfile.TemporaryDirectory(prefix="sell-fish-picker-cycle-") as folder:
            exercise(args.exe.resolve(), Path(folder), title, args.cycles, args.require_ime)
    finally:
        source.terminate()
        source.wait(timeout=5)
        win32api.SetCursorPos(cursor)
        if gui.IsWindow(foreground):
            ctypes.windll.user32.SetForegroundWindow(foreground)
