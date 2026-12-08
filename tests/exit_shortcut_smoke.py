"""Exercise target loss and joint exit on an idle Windows desktop using only disposable windows."""
import ctypes
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import win32api
import win32con as wc
import win32gui as gui


def fixture(title, log, veto):
    def handle(hwnd, msg, wp, lp):
        if msg == wc.WM_CLOSE:
            with log.open("a", encoding="utf8") as file:
                file.write(json.dumps([gui.GetWindowText(hwnd), gui.IsWindowVisible(hwnd),
                                       gui.GetWindowLong(hwnd, wc.GWL_EXSTYLE)]) + "\n")
            if not veto or gui.MessageBox(hwnd, "保存测试文档？", title + "-confirm", wc.MB_OKCANCEL) == wc.IDOK:
                gui.DestroyWindow(hwnd)
            return 0
        return gui.DefWindowProc(hwnd, msg, wp, lp)

    cls = gui.WNDCLASS()
    cls.hInstance = win32api.GetModuleHandle(None)
    cls.lpszClassName, cls.lpfnWndProc = title, handle
    cls.hbrBackground = wc.COLOR_WINDOW + 1
    gui.RegisterClass(cls)
    for suffix in ("", "-peer"):
        hwnd = gui.CreateWindow(title, title + suffix, wc.WS_POPUP, 0, 0, 170, 65, 0, 0, cls.hInstance, None)
        gui.ShowWindow(hwnd, wc.SW_SHOWNOACTIVATE)
    gui.PumpMessages()


if len(sys.argv) > 1 and sys.argv[1] == "--fixture":
    fixture(sys.argv[2], Path(sys.argv[3]), sys.argv[4] == "veto")
    raise SystemExit

from mini_toolbar_smoke import collapse, controller, field, invoke, tab, toggle, visible_ids
from mouse_shortcut_smoke import arm_recorder, gesture, place_panel
from shortcut_smoke import chord, free_keys, RCTRL
from ui_smoke import alpha, wait
from window_picker_smoke import checked_click


@contextmanager
def windows(folder, veto=False):
    title = "0001-ExitQA-" + uuid.uuid4().hex[:8]
    log = folder / (title + ".jsonl")
    proc = subprocess.Popen([sys.executable, "-B", __file__, "--fixture", title, str(log), "veto" if veto else "accept"])
    try:
        wait(lambda: gui.FindWindow(title, title + "-peer"), "two disposable windows ready")
        yield gui.FindWindow(title, title), gui.FindWindow(title, title + "-peer"), log
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def place(panel, target, peer):
    _, top, right, _ = place_panel(panel)
    for hwnd, y in ((target, top + 60), (peer, top + 170)):
        gui.SetWindowPos(hwnd, wc.HWND_TOPMOST, right - 190, y, 0, 0, wc.SWP_NOSIZE | wc.SWP_NOACTIVATE)


def bind(panel, target, profile):
    tab(panel, "BasicTab")
    picker = field(panel, "PickWindowButton")
    hidden = field(panel, "HiddenBox")
    picker.iface_invoke.Invoke()
    wait(lambda: not picker.is_enabled(), "window picker ready")
    checked_click(gui.ClientToScreen(target, (40, 30)), target)
    wait(hidden.is_enabled, "target bound")
    assert json.loads((profile / "recovery.json").read_text("utf-8-sig"))["Identity"]["Handle"] == target


def focus_peer(peer):
    checked_click(gui.ClientToScreen(peer, (40, 30)), peer)
    wait(lambda: gui.GetForegroundWindow() == peer, "peer has focus")


def target_loss(exe, folder, style):
    profile = folder / style
    profile.mkdir()
    (profile / "mini-appearance.json").write_text(json.dumps({"Style": style, "Slots": ["hide"]}), encoding="utf8")
    with windows(folder) as (target, peer, _), controller(exe, profile) as panel:
        place(panel, target, peer)
        bind(panel, target, profile)
        tab(panel, "SettingsTab")
        collapse(panel, ["hide"])
        hwnd = panel.handle
        before = gui.GetWindowRect(hwnd)
        focus_peer(peer)
        gui.PostMessage(target, wc.WM_CLOSE, 0, 0)
        wait(lambda: json.loads((profile / "recovery.json").read_text("utf-8-sig")) is None, "closed target released")
        ids = visible_ids(panel)
        after = gui.GetWindowRect(hwnd)
        assert "ImeExpandButton" in ids and after == before, f"target loss changed toolbar from {before} to {after}"
        assert gui.GetForegroundWindow() == peer
        invoke(panel, "ImeExpandButton")
        field(panel, "MiniStyleBox")
        assert "已关闭" in field(panel, "StatusText").window_text()
        bind(panel, peer, profile)
        invoke(panel, "ExitButton")
        wait(lambda: not gui.IsWindow(hwnd), "ordinary panel close")
        assert gui.IsWindow(peer)
    print("PASS target loss preserves", style, "toolbar, position, focus and page", flush=True)


def joint_exit(exe, folder):
    profile = folder / "exit"
    profile.mkdir()
    path = profile / "exit-shortcut.json"
    key = free_keys()[0]
    with windows(folder) as (target, peer, log), controller(exe, profile) as panel:
        place(panel, target, peer)
        tab(panel, "ShortcutsTab")
        assert field(panel, "ExitShortcutBox").get_value() == ""
        box, _ = arm_recorder(panel, "ExitShortcutBox")
        chord(RCTRL, key)
        wait(lambda: "右 Ctrl" in box.get_value(), "recorded exit keyboard chord")
        arm_recorder(panel, "HideShortcutBox")
        chord(RCTRL, key)
        wait(lambda: "已分配给「退出」" in field(panel, "StatusText").window_text(), "exit shortcut conflict preserves binding")
        bind(panel, target, profile)
        original = gui.GetWindowLong(target, wc.GWL_EXSTYLE)
        title = gui.GetWindowText(target)
        field(panel, "OpacityInput").set_edit_text("20")
        wait(lambda: alpha(target) == 51, "target dimmed")
        toggle(panel, "ClickThroughBox")
        toggle(panel, "HiddenBox")
        wait(lambda: not gui.IsWindowVisible(target), "target hidden")
        collapse(panel, ["hide", "clickThrough", "topmost"])
        hwnd = panel.handle
        focus_peer(peer)
        chord(RCTRL, key)
        wait(lambda: not gui.IsWindow(hwnd) and not gui.IsWindow(target), "keyboard closes target and mini toolbar")
        assert gui.IsWindow(peer)
        assert [json.loads(row) for row in log.read_text().splitlines()] == [[title, 1, original]]
        assert json.loads((profile / "recovery.json").read_text("utf-8-sig")) is None

    with windows(folder, veto=True) as (target, peer, log), controller(exe, profile) as panel:
        place(panel, target, peer)
        tab(panel, "ShortcutsTab")
        assert "右 Ctrl" in field(panel, "ExitShortcutBox").get_value()
        box, _ = arm_recorder(panel, "ExitShortcutBox")
        chord(wc.VK_BACK)
        wait(lambda: json.loads(path.read_text("utf-8-sig")) is None, "Backspace clears exit shortcut")
        box, pt = arm_recorder(panel, "ExitShortcutBox")
        gesture("WheelLeft", panel.handle, pt, RCTRL)
        wait(lambda: "滚轮向左" in box.get_value(), "recorded exit mouse chord")
        bind(panel, target, profile)
        original = gui.GetWindowLong(target, wc.GWL_EXSTYLE)
        title = gui.GetWindowText(target)
        field(panel, "OpacityInput").set_edit_text("0")
        wait(lambda: alpha(target) == 0, "target transparent")
        hwnd = panel.handle
        gesture("WheelLeft", peer, gui.ClientToScreen(peer, (40, 30)), RCTRL, amount=-240)
        wait(lambda: not gui.IsWindow(hwnd) and gui.FindWindow("#32770", title + "-confirm"),
             "sell fish exits while the restored target shows its save prompt")
        prompt = gui.FindWindow("#32770", title + "-confirm")
        assert gui.GetWindow(prompt, wc.GW_OWNER) == target and gui.IsWindowVisible(prompt)
        gui.PostMessage(gui.GetDlgItem(prompt, wc.IDCANCEL), wc.BM_CLICK, 0, 0)
        wait(lambda: not gui.IsWindow(prompt) and gui.IsWindowEnabled(target), "target accepts cancel")
        assert [json.loads(row) for row in log.read_text().splitlines()] == [[title, 1, original]]
        assert gui.IsWindow(target) and gui.IsWindow(peer) and alpha(target) == 255
        with controller(exe, profile) as unbound:
            place(unbound, target, peer)
            hwnd = unbound.handle
            gesture("WheelLeft", peer, gui.ClientToScreen(peer, (40, 30)), RCTRL)
            wait(lambda: not gui.IsWindow(hwnd), "unbound shortcut exits only sell fish")
            assert gui.IsWindow(target) and gui.IsWindow(peer) and len(log.read_text().splitlines()) == 1
    print("PASS joint exit, restored target on cancellation, persistence and unbound exit", flush=True)


if __name__ == "__main__":
    ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    exe = Path(sys.argv[1]).resolve(strict=True)
    cursor, foreground = gui.GetCursorPos(), gui.GetForegroundWindow()
    try:
        with tempfile.TemporaryDirectory(prefix="sell-fish-exit-") as folder:
            for skin in ("initial", "input-method"):
                target_loss(exe, Path(folder), skin)
            joint_exit(exe, Path(folder))
    finally:
        win32api.SetCursorPos(cursor)
        if gui.IsWindow(foreground):
            ctypes.windll.user32.SetForegroundWindow(foreground)
