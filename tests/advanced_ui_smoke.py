"""Verify the screen eyedropper and per-color transparency with disposable windows on an idle Windows desktop."""
import ctypes
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import win32api
import win32con as wc
import win32gui as gui


SIZE = (288, 144)
BLUE, NEAR_BLUE, AMBER = (40, 80, 216), (48, 89, 208), (251, 175, 74)
CHECKER = ((72, 119, 113), (198, 217, 196))
PALETTE = (BLUE, AMBER, NEAR_BLUE, (20, 180, 40), (145, 44, 196), (199, 35, 111), (40, 180, 190), (208, 115, 67))


def fixture(title):
    edges = [0, 0]
    roles = {}

    def fill(dc, rect, rgb):
        brush = gui.CreateSolidBrush(win32api.RGB(*rgb))
        try:
            gui.FillRect(dc, rect, brush)
        finally:
            gui.DeleteObject(brush)

    def paint(hwnd, dc):
        role = roles.get(hwnd)
        if role == "-backdrop":
            for y in range(0, SIZE[1], 24):
                for x in range(0, SIZE[0], 24):
                    fill(dc, (x, y, x + 24, y + 24), CHECKER[(x // 24 + y // 24) % 2])
        elif role == "-palette":
            for i, rgb in enumerate(PALETTE):
                x, y = (i % 4) * 40, (i // 4) * 18
                fill(dc, (x, y, x + 20, y + 18), rgb)
                fill(dc, (x + 20, y, x + 40, y + 18), tuple(255 - c for c in rgb))
        else:
            fill(dc, (0, 0, *SIZE), BLUE)
            # Distinct shades make both the matching range and the retained colors visible.
            fill(dc, (16, 108, 80, 128), NEAR_BLUE)
            fill(dc, (235, 16, 263, 44), AMBER)
            fill(dc, (112, 94, 184, 102), (244, 239, 216))
            for line in range(50):
                fill(dc, (149 - line // 2, 39 + line, 150, 40 + line), (244, 239, 216))
                fill(dc, (153, 44 + line, 154 + line // 2, 45 + line), (230, 116, 88))

    def proc(hwnd, msg, wp, lp):
        if msg == wc.WM_PAINT:
            dc, ps = gui.BeginPaint(hwnd)
            try:
                paint(hwnd, dc)
            finally:
                gui.EndPaint(hwnd, ps)
            return 0
        if roles.get(hwnd) == "-palette":
            if msg == wc.WM_LBUTTONDOWN:
                edges[0] += 1
            if msg == wc.WM_LBUTTONUP:
                edges[1] += 1
            if msg == wc.WM_APP:
                return edges[wp]
        return gui.DefWindowProc(hwnd, msg, wp, lp)

    cls = gui.WNDCLASS()
    cls.hInstance = win32api.GetModuleHandle(None)
    cls.lpszClassName, cls.lpfnWndProc = title, proc
    gui.RegisterClass(cls)
    for suffix, size in (("-backdrop", SIZE), ("", SIZE), ("-palette", (160, 36))):
        hwnd = gui.CreateWindow(title, title + suffix, wc.WS_POPUP, 0, 0, *size, 0, 0, cls.hInstance, None)
        roles[hwnd] = suffix
        gui.ShowWindow(hwnd, wc.SW_SHOWNOACTIVATE)
    gui.PumpMessages()


if len(sys.argv) > 1 and sys.argv[1] == "--target":
    fixture(sys.argv[2])
    raise SystemExit

from mini_toolbar_smoke import choose_item, controller, desktop, field, visible_ids
import win32process
from tint_ui_smoke import screen_rgb
from ui_smoke import wait
from window_picker_smoke import checked_click, escape


def tab(panel, name):
    # Use the physical tab so both selection and keyboard focus follow the page the user sees.
    point = field(panel, name).rectangle().mid_point()
    checked_click((point.x, point.y), panel.handle)
    field(panel, {"BasicTab": "TargetBox", "AdvancedTab": "KeyEnabled"}[name])


def test(exe, profile, title, capture=None):
    target, backdrop, palette = [gui.FindWindow(title, title + suffix) for suffix in ("", "-backdrop", "-palette")]
    with controller(exe, profile) as panel:
        monitor = win32api.MonitorFromWindow(panel.handle)
        left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Work"]
        x = right - SIZE[0] - 16 if panel.rectangle().mid_point().x < (left + right) / 2 else left + 16
        y = bottom - SIZE[1] - 48
        flags = wc.SWP_NOSIZE | wc.SWP_NOACTIVATE
        for hwnd in (backdrop, target):
            gui.SetWindowPos(hwnd, wc.HWND_TOPMOST, x, y, 0, 0, flags)
        # Sample from another window, on a secondary monitor when one is available.
        px, py = x, y - 60
        for other, _, _ in win32api.EnumDisplayMonitors(None, None):
            if int(other) != int(monitor):
                ml, mt, mr, mb = win32api.GetMonitorInfo(other)["Work"]
                px, py = ml + 20, mb - 80
                break
        gui.SetWindowPos(palette, wc.HWND_TOPMOST, px, py, 0, 0, flags)

        tab(panel, "AdvancedTab")
        enabled = field(panel, "KeyEnabled")
        dropper = field(panel, "KeyEyedropper")
        keep = field(panel, "KeyKeepSelected")
        assert not enabled.is_enabled() and not dropper.is_enabled() and not keep.is_enabled()
        tab(panel, "BasicTab")
        choose_item(panel, field(panel, "TargetBox"), title + " ")
        tab(panel, "AdvancedTab")
        wait(dropper.is_enabled, "bound target enables screen color picking")
        assert not enabled.is_enabled() and not any(i.startswith("KeyRow.") for i in visible_ids(panel))
        assert keep.is_enabled() and keep.get_toggle_state() == 0

        inverted = screen_rgb(gui.ClientToScreen(palette, (12, 14)), palette) == tuple(255 - c for c in BLUE)
        def source_point(index):
            return gui.ClientToScreen(palette, (40 * (index % 4) + (28 if inverted else 8), 18 * (index // 4) + 8))

        def looks_like(xx, yy, rgb):
            expected = tuple(255 - c for c in rgb) if inverted else rgb
            actual = screen_rgb(gui.ClientToScreen(target, (xx, yy)), target)
            return all(abs(a - b) <= 3 for a, b in zip(actual, expected))

        def click_dropper(label):
            # Both clicks must reach the button, including while the global picker is armed.
            p = dropper.rectangle().mid_point()
            checked_click((p.x, p.y), panel.handle)
            wait(lambda: dropper.window_text() == label, "eyedropper " + label)

        def row(number, name):
            return field(panel, f"KeyRow.{number}.{name}")

        def rows():
            return {i for i in visible_ids(panel) if i.startswith("KeyRow.") and i.endswith(".Color")}

        def pick(index):
            point = source_point(index)
            assert screen_rgb(point, palette) == PALETTE[index]
            checked_click(point, palette)

        def pick_done():
            escape()
            wait(lambda: dropper.window_text() == "吸管添加", "Esc finishes picking")

        keep.iface_toggle.Toggle()
        wait(lambda: "添加前显示原窗口" in field(panel, "AdvancedHint").window_text() and
             looks_like(12, 12, BLUE) and looks_like(250, 30, AMBER), "empty keep selection preserves the original")
        keep.iface_toggle.Toggle()
        wait(lambda: "用吸管连续" in field(panel, "AdvancedHint").window_text(), "switch empty list back to normal")
        # Esc immediately after the ready label must work even on a fresh picker.
        for _ in range(3):
            click_dropper("完成取色")
            pick_done()
        assert not rows()
        if capture:
            capture(target, "before")
        click_dropper("完成取色")
        pick(0)
        pick(1)
        pick(0)
        wait(lambda: len(rows()) == 2, "one eyedropper session adds blue and amber only once")
        assert "#2850D8" in row(1, "Color").window_text() and "#FBAF4A" in row(2, "Color").window_text()
        assert [gui.SendMessage(palette, wc.WM_APP, n, 0) for n in range(2)] == [0, 0]
        click_dropper("吸管添加")
        wait(lambda: (looks_like(12, 12, CHECKER[0]) and looks_like(36, 12, CHECKER[1]) and
                      looks_like(30, 116, NEAR_BLUE) and looks_like(250, 30, CHECKER[1])),
             "blue and amber both transparent, near-blue still intact")
        assert enabled.get_toggle_state() == 1
        assert row(1, "Range").get_value() == "0" and row(1, "Strength").get_value() == "100"
        row(1, "Range").set_edit_text("15")
        wait(lambda: looks_like(30, 116, CHECKER[1]), "only blue range widened")
        row(2, "Strength").set_edit_text("45")
        mixed = tuple(a * .55 + b * .45 for a, b in zip(AMBER, CHECKER[1]))
        wait(lambda: looks_like(250, 30, mixed) and looks_like(12, 12, CHECKER[0]), "independent amber strength")
        if capture:
            capture(target, "after-multiple")
        keep.iface_toggle.Toggle()
        kept_amber = tuple(a * .45 + b * .55 for a, b in zip(AMBER, CHECKER[1]))
        wait(lambda: (looks_like(12, 12, BLUE) and looks_like(30, 116, NEAR_BLUE) and
                      looks_like(250, 30, kept_amber) and looks_like(148, 84, CHECKER[1])),
             "keep the union of both colors at independent strengths and make the sail transparent")
        assert field(panel, "KeyStrengthHeading").window_text() == "保留强度 (%)"
        assert "保留强度" in row(2, "Strength").element_info.name
        if capture:
            capture(panel.handle, "rules")
        tab(panel, "BasicTab")
        hidden = field(panel, "HiddenBox")
        hidden.iface_toggle.Toggle()
        wait(lambda: not gui.IsWindowVisible(target), "hide target with keep mode active")
        hidden.iface_toggle.Toggle()
        wait(lambda: gui.IsWindowVisible(target) and looks_like(148, 84, CHECKER[1]) and looks_like(250, 30, kept_amber),
             "show target with its previous kept colors")
        tab(panel, "AdvancedTab")
        click_dropper("完成取色")
        wait(lambda: looks_like(250, 30, AMBER) and looks_like(148, 84, (244, 239, 216)),
             "show the full original for another sample in keep mode")
        pick(1)
        pick_done()
        wait(lambda: looks_like(148, 84, CHECKER[1]) and looks_like(250, 30, kept_amber), "resume keep mode after eyedropper")
        assert len(rows()) == 2 and row(2, "Strength").get_value() == "45"
        enabled.iface_toggle.Toggle()
        wait(lambda: looks_like(12, 12, BLUE) and looks_like(250, 30, AMBER), "master switch pauses all rules")
        keep.iface_toggle.Toggle()
        assert enabled.get_toggle_state() == 0 and looks_like(12, 12, BLUE)
        enabled.iface_toggle.Toggle()
        wait(lambda: looks_like(12, 12, CHECKER[0]) and looks_like(250, 30, mixed), "master switch restores rules")
        row(2, "Strength").set_edit_text("0")
        wait(lambda: looks_like(250, 30, AMBER) and looks_like(12, 12, CHECKER[0]), "zero affects only amber")
        row(2, "Strength").set_edit_text("45")
        wait(lambda: looks_like(250, 30, mixed), "restore amber strength")
        row(1, "Delete").iface_invoke.Invoke()
        wait(lambda: len(rows()) == 1 and looks_like(12, 12, BLUE) and looks_like(250, 30, mixed),
             "deleting blue keeps amber at its own strength")
        row(2, "Delete").iface_invoke.Invoke()
        wait(lambda: not rows() and not enabled.is_enabled() and looks_like(250, 30, AMBER), "deleting last rule restores window")

        # Unconstrained WinUI flyouts can be separate HWNDs. Search only this controller's process.
        pid = panel.element_info.process_id
        def popup_control(auto_id):
            for window in desktop.windows(process=pid):
                for item in window.descendants():
                    if item.element_info.automation_id == auto_id and item.is_visible():
                        return item
            return None

        def palette_color(button, rgb):
            button.iface_invoke.Invoke()
            wait(lambda: popup_control("HexTextBox") and popup_control("KeyPaletteConfirm"), "color palette opens")
            hex_box = popup_control("HexTextBox")
            hex_box.set_focus()
            hex_box.set_edit_text(rgb)
            assert win32process.GetWindowThreadProcessId(gui.GetForegroundWindow())[1] == pid
            # Clicking the real confirmation button commits the hex field through focus loss.
            # Tabbing past the field can instead dismiss a flyout in its own popup HWND.
            confirm = popup_control("KeyPaletteConfirm").rectangle().mid_point()
            point = (confirm.x, confirm.y)
            root = gui.GetAncestor(gui.WindowFromPoint(point), 2)
            assert win32process.GetWindowThreadProcessId(root)[1] == pid
            checked_click(point, root)
            wait(lambda: popup_control("HexTextBox") is None, "color confirmed")

        palette_color(field(panel, "KeyPaletteAdd"), "#2850D8")
        wait(lambda: looks_like(12, 12, CHECKER[0]) and looks_like(250, 30, AMBER), "palette adds a rule")
        if capture:
            capture(target, "after")
        row(3, "Range").set_edit_text("15")
        wait(lambda: looks_like(30, 116, CHECKER[1]), "palette rule range committed")
        palette_color(row(3, "Color"), "#FBAF4A")
        wait(lambda: looks_like(12, 12, BLUE) and looks_like(250, 30, CHECKER[1]), "editing swatch preserves row identity")
        assert row(3, "Range").get_value() == "15"
        row(3, "Range").set_edit_text("0")
        keep.iface_toggle.Toggle()
        wait(lambda: (looks_like(12, 12, CHECKER[0]) and looks_like(30, 116, CHECKER[1]) and
                      looks_like(250, 30, AMBER) and looks_like(148, 84, CHECKER[1]) and looks_like(156, 84, CHECKER[1])),
             "only the selected amber square remains")
        if capture:
            capture(target, "keep-amber")
        row(3, "Strength").set_edit_text("0")
        wait(lambda: looks_like(250, 30, CHECKER[1]) and looks_like(12, 12, CHECKER[0]),
             "a zero retention rule leaves the entire image transparent")
        row(3, "Delete").iface_invoke.Invoke()
        wait(lambda: not enabled.is_enabled() and looks_like(250, 30, AMBER) and looks_like(12, 12, BLUE),
             "deleting the last kept color restores the whole original")
        assert keep.get_toggle_state() == 1
        palette_color(field(panel, "KeyPaletteAdd"), "#FBAF4A")
        wait(lambda: looks_like(12, 12, CHECKER[0]) and looks_like(250, 30, AMBER), "first new color uses selected mode")
        click_dropper("完成取色")
        tab(panel, "BasicTab")
        choose_item(panel, field(panel, "TargetBox"), "释放")
        wait(lambda: looks_like(12, 12, BLUE) and looks_like(250, 30, AMBER), "release restores original appearance")
        tab(panel, "AdvancedTab")
        assert not rows() and not dropper.is_enabled()
        tab(panel, "BasicTab")
        choose_item(panel, field(panel, "TargetBox"), title + " ")
        tab(panel, "AdvancedTab")
        assert dropper.is_enabled() and not rows() and not enabled.is_enabled() and keep.get_toggle_state() == 0
        click_dropper("完成取色")
        for i in range(len(PALETTE)):
            pick(i)
        pick_done()
        wait(lambda: "共 8 色" in field(panel, "AdvancedHint").window_text(), "eight colors retained beyond the viewport")
        wait(lambda: (looks_like(12, 12, CHECKER[0]) and looks_like(30, 116, CHECKER[1]) and
                      looks_like(250, 30, CHECKER[1]) and looks_like(148, 84, (244, 239, 216))),
             "eight-rule GPU mask keeps the unselected sail intact")
        keep.iface_toggle.Toggle()
        wait(lambda: (looks_like(12, 12, BLUE) and looks_like(30, 116, NEAR_BLUE) and
                      looks_like(250, 30, AMBER) and looks_like(148, 84, CHECKER[1])),
             "reverse the same eight-color selection without losing its rules")
        scroll = field(panel, "KeyScroll").iface_scroll
        assert scroll.CurrentVerticallyScrollable
        scroll.SetScrollPercent(-1, 100)
        last = row(8, "Color")
        assert "#D07343" in last.window_text() and not last.element_info.element.CurrentIsOffscreen
        row(8, "Delete").iface_invoke.Invoke()
        wait(lambda: "共 7 色" in field(panel, "AdvancedHint").window_text(), "remove the last color after scrolling")
        scroll.SetScrollPercent(-1, 0)
        assert "#2850D8" in row(1, "Color").window_text() and row(1, "Strength").get_value() == "100"



def run(exe, capture=None):
    ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    title = "0001-KeyQA-" + uuid.uuid4().hex[:7]
    cursor, foreground = gui.GetCursorPos(), gui.GetForegroundWindow()
    process = subprocess.Popen([sys.executable, "-B", __file__, "--target", title])
    try:
        wait(lambda: gui.IsWindowVisible(gui.FindWindow(title, title + "-palette")), "disposable surfaces opened")
        with tempfile.TemporaryDirectory(prefix="sell-fish-key-") as folder:
            test(exe, Path(folder), title, capture)
    finally:
        process.terminate()
        process.wait(timeout=5)
        win32api.SetCursorPos(cursor)
        if gui.IsWindow(foreground):
            ctypes.windll.user32.SetForegroundWindow(foreground)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
