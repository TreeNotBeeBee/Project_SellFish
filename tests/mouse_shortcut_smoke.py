"""Exercise mouse shortcut recording and global routing on an idle Windows desktop."""
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

import win32api
import win32con as wc
import win32gui as gui


def fixture(title):
    counts = {}

    def handle(hwnd, msg, wp, lp):
        if msg == wc.WM_APP:
            return counts.get((hwnd, wp), 0)
        if 0x201 <= msg <= 0x20E:
            counts[hwnd, msg] = counts.get((hwnd, msg), 0) + 1
            return 1
        return gui.DefWindowProc(hwnd, msg, wp, lp)

    cls = gui.WNDCLASS()
    cls.hInstance = win32api.GetModuleHandle(None)
    cls.lpszClassName, cls.lpfnWndProc = title, handle
    cls.hbrBackground = wc.COLOR_WINDOW + 1
    gui.RegisterClass(cls)
    for suffix in ("", "-mouse-pad"):
        hwnd = gui.CreateWindow(title, title + suffix, wc.WS_POPUP, 0, 0, 190, 85, 0, 0, cls.hInstance, None)
        gui.ShowWindow(hwnd, wc.SW_SHOWNOACTIVATE)
    gui.PumpMessages()


if len(sys.argv) > 1 and sys.argv[1] == "--fixture":
    fixture(sys.argv[2])
    raise SystemExit

from pywinauto import win32functions, win32structures
from mini_toolbar_smoke import choose_item, controller, field, tab, visible_ids
from shortcut_smoke import edge, chord, LCTRL, RCTRL
from ui_smoke import alpha, wait
from window_picker_smoke import checked_click, escape

FILES = {"Hide": "shortcut.json", "Through": "passthrough-shortcut.json",
         "OpacityUp": "opacity-increase-shortcut.json", "OpacityDown": "opacity-decrease-shortcut.json"}
BUTTONS = {"Left": (0x02, 0x04, 0), "Right": (0x08, 0x10, 0), "Middle": (0x20, 0x40, 0),
           "X1": (0x80, 0x100, 1), "X2": (0x80, 0x100, 2)}
WHEELS = {"WheelUp": (0x800, 120), "WheelDown": (0x800, -120),
          "WheelRight": (0x1000, 120), "WheelLeft": (0x1000, -120)}


def send(flags, value=0):
    event = win32structures.INPUT()
    event.type = 0  # INPUT_MOUSE
    event.mi.dwFlags, event.mi.mouseData = flags, value & 0xFFFFFFFF
    assert win32functions.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) == 1


def point_on(hwnd, point):
    win32api.SetCursorPos(point)
    hit = gui.GetAncestor(gui.WindowFromPoint(point), 2)
    assert hit == hwnd, f"test point {point} within {gui.GetWindowRect(hwnd)} is covered by {gui.GetClassName(hit)} {gui.GetWindowRect(hit)}"


def place_panel(panel):
    area = win32api.GetMonitorInfo(win32api.MonitorFromWindow(panel.handle))["Work"]
    gui.SetWindowPos(panel.handle, wc.HWND_TOPMOST, area[0]+16, area[1]+16, 0, 0, wc.SWP_NOSIZE | wc.SWP_NOACTIVATE)
    return area


def gesture(name, hwnd, point, modifier=0, amount=None):
    point_on(hwnd, point)
    if modifier:
        edge(modifier, True)
    try:
        if name in BUTTONS:
            down, up, value = BUTTONS[name]
            send(down, value)
            send(up, value)
        else:
            flag, delta = WHEELS[name]
            send(flag, delta if amount is None else amount)
    finally:
        if modifier:
            edge(modifier, False)


def arm_recorder(panel, name):
    box = field(panel, name)
    mid = box.rectangle().mid_point()
    point = (mid.x, mid.y)
    checked_click(point, panel.handle)
    wait(lambda: "正在录入" in box.element_info.element.CurrentHelpText, name + " recording")
    assert gui.GetForegroundWindow() == panel.handle
    return box, point


def exercise(exe, profile, title):
    target, pad = [gui.FindWindow(title, title + suffix) for suffix in ("", "-mouse-pad")]
    visible = lambda: bool(gui.IsWindowVisible(target))
    through = lambda: bool(gui.GetWindowLong(target, wc.GWL_EXSTYLE) & wc.WS_EX_TRANSPARENT)
    def count(msg):
        return gui.SendMessage(pad, wc.WM_APP, msg, 0)

    for file in FILES.values():
        (profile / file).write_text("null", encoding="utf8")

    def saved(action):
        return json.loads((profile / FILES[action]).read_text(encoding="utf-8-sig"))

    def bind_target(panel):
        tab(panel, "BasicTab")
        picker = field(panel, "PickWindowButton")
        picker.iface_invoke.Invoke()
        wait(lambda: not picker.is_enabled(), "waiting to select target")
        checked_click(gui.ClientToScreen(target, (50, 45)), target)
        wait(field(panel, "HiddenBox").is_enabled, "disposable target bound")
        assert json.loads((profile / "recovery.json").read_text("utf-8-sig"))["Identity"]["Handle"] == target

    with controller(exe, profile) as panel:
        left, top, right, bottom = place_panel(panel)
        tab(panel, "ShortcutsTab")
        assert not any(key.endswith("ShortcutClear") for key in visible_ids(panel))
        x = right - 200 if panel.rectangle().mid_point().x < (left + right) / 2 else left + 10
        for hwnd, y in ((target, top + 50), (pad, top + 170)):
            gui.SetWindowPos(hwnd, wc.HWND_TOPMOST, x, y, 0, 0, wc.SWP_NOSIZE | wc.SWP_NOACTIVATE)
        pt = gui.ClientToScreen(pad, (35, 30))

        def record(action, name, modifier=0, outside=False):
            before = saved(action)
            box, location = arm_recorder(panel, action + "ShortcutBox")
            assert saved(action) == before
            gesture(name, pad if outside else panel.handle, pt if outside else location, modifier)
            wait(lambda: (saved(action) or {}).get("Mouse") == name and box.get_value() != "", "recorded " + name)
            return box.get_value()

        assert "左键" in record("Hide", "Left")
        original = count(wc.WM_LBUTTONUP)
        gesture("Left", pad, pt)
        wait(lambda: count(wc.WM_LBUTTONUP) == original + 1 and visible(), "unbound mouse passes through")
        bind_target(panel)
        tab(panel, "ShortcutsTab")

        point_on(pad, pt)
        start = count(wc.WM_LBUTTONUP)
        send(0x02)
        try:
            time.sleep(.10)
            assert visible()
        finally:
            send(0x04)
        wait(lambda: not visible() and count(wc.WM_LBUTTONUP) == start + 1, "bare left click reaches pad and toggles on release")
        gesture("Left", pad, pt)
        wait(visible, "left click can restore hidden target")
        point_on(pad, pt)
        send(0x02)
        try:
            point_on(pad, (pt[0]+30, pt[1]))
            time.sleep(.08)
        finally:
            send(0x04)
        time.sleep(.12)
        assert visible(), "drag must not toggle hide"

        for name, label in (("Right", "右键"), ("Middle", "中键"), ("X2", "侧键 2")):
            assert label in record("Through", name, outside=name == "X2")
            msg = {"Right": wc.WM_RBUTTONUP, "Middle": wc.WM_MBUTTONUP, "X2": 0x020C}[name]
            before = count(msg)
            gesture(name, pad, pt)
            wait(through, name + " enables click-through")
            gesture(name, pad, pt)
            wait(lambda: not through(), name + " disables click-through")
            assert count(msg) == before + (2 if name == "Right" else 0)
        assert "侧键 1" in record("Hide", "X1")
        gesture("X1", pad, pt)
        wait(lambda: not visible(), "X1 and X2 are independent")
        gesture("X1", pad, pt)
        wait(visible, "X1 restores hidden target")

        record("OpacityUp", "WheelUp")
        record("OpacityDown", "WheelDown")
        tab(panel, "BasicTab")
        field(panel, "OpacityInput").set_edit_text("50")
        def at(percent):
            return alpha(target) == round(percent * 255 / 100)
        wait(lambda: at(50), "starting opacity")
        gesture("WheelUp", pad, pt, amount=60)
        time.sleep(.12)
        assert at(50)
        gesture("WheelUp", pad, pt, amount=60)
        wait(lambda: at(60), "two half-deltas make one notch")
        gesture("WheelDown", pad, pt, amount=-240)
        wait(lambda: at(40), "two wheel notches make two steps")
        tab(panel, "ShortcutsTab")
        record("OpacityUp", "WheelRight")
        record("OpacityDown", "WheelLeft")
        gesture("WheelRight", pad, pt)
        wait(lambda: at(50), "wheel tilt right")
        gesture("WheelLeft", pad, pt)
        wait(lambda: at(40), "wheel tilt left")
        assert "右 Ctrl" in record("OpacityUp", "WheelUp", RCTRL)
        gesture("WheelUp", pad, pt, LCTRL)
        time.sleep(.12)
        assert at(40)
        gesture("WheelUp", pad, pt, RCTRL)
        wait(lambda: at(50), "right Ctrl plus wheel matches exactly")
        old_hide = saved("Hide")
        box, point = arm_recorder(panel, "HideShortcutBox")
        gesture("WheelUp", panel.handle, point, RCTRL)
        wait(lambda: "已分配" in field(panel, "StatusText").window_text(), "duplicate mouse chord rejected")
        assert saved("Hide") == old_hide
        arm_recorder(panel, "HideShortcutBox")
        escape()
        wait(lambda: "侧键 1" in box.get_value(), "Esc preserves old mouse shortcut")

        # The picker owns external sample clicks even when left click is assigned globally.
        record("Hide", "Left")
        tab(panel, "AdvancedTab")
        picker = field(panel, "KeyEyedropper")
        picker.iface_invoke.Invoke()
        wait(lambda: picker.window_text() == "完成取色", "eyedropper armed")
        gesture("Left", pad, pt)
        field(panel, "KeyRow.1.Color")
        assert visible()
        escape()
        wait(lambda: picker.window_text() == "吸管添加", "eyedropper finished")
        tab(panel, "BasicTab")
        choose_item(panel, field(panel, "TargetBox"), "释放")
        wait(lambda: visible() and not through() and at(100), "releasing restores the target")
        before = count(0x020C)
        gesture("X2", pad, pt)
        wait(lambda: count(0x020C) == before + 1, "unbound side button reaches the pad")

    with controller(exe, profile) as panel:
        place_panel(panel)
        tab(panel, "ShortcutsTab")
        assert "左键" in field(panel, "HideShortcutBox").get_value()
        assert "侧键 2" in field(panel, "ThroughShortcutBox").get_value()
        assert "右 Ctrl" in field(panel, "OpacityUpShortcutBox").get_value()
        bind_target(panel)
        gesture("Left", pad, pt)
        wait(lambda: not visible(), "saved mouse binding fires after restart")
        gesture("Left", pad, pt)
        wait(visible, "target restored after restart")
        tab(panel, "ShortcutsTab")
        arm_recorder(panel, "HideShortcutBox")
        chord(wc.VK_BACK)
        wait(lambda: saved("Hide") is None, "Backspace clears mouse binding")
        gesture("Left", pad, pt)
        time.sleep(.12)
        assert visible()
    print("PASS mouse bindings, routing, wheel steps, picker, conflict, restart, and Backspace", flush=True)


if __name__ == "__main__":
    ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    title = "0001-MouseQA-" + uuid.uuid4().hex[:8]
    cursor, foreground = gui.GetCursorPos(), gui.GetForegroundWindow()
    process = subprocess.Popen([sys.executable, "-B", __file__, "--fixture", title])
    try:
        wait(lambda: gui.FindWindow(title, title + "-mouse-pad"), "mouse test windows ready")
        with tempfile.TemporaryDirectory(prefix="sell-fish-mouse-") as folder:
            exercise(Path(sys.argv[1]).resolve(), Path(folder), title)
    finally:
        process.terminate()
        process.wait(timeout=5)
        win32api.SetCursorPos(cursor)
        if gui.IsWindow(foreground):
            ctypes.windll.user32.SetForegroundWindow(foreground)
