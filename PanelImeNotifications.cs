using System.Runtime.InteropServices;

namespace WindowPilot;

/// <summary>Keeps the IME's hidden notification window with the panel on Windows 10.</summary>
internal sealed class PanelImeNotifications(nint panel)
{
    private const string BridgeClass = "Microsoft.UI.Content.DesktopChildSiteBridge";
    private const string InputClass = "InputSiteWindowClass";
    private const string NotificationClass = "OimeTsfNotifyWindow";
    private bool _moving;

    internal void BeforeWindowMessage(uint message, nuint wParam)
    {
        // 豆包输入法有时把隐藏通知窗建在 WinUI 的输入区域下。WinUI 在处理
        // WM_WINDOWPOSCHANGED 时会检查子树并关闭整个内容区，下一次调整大小或焦点就会闪退。
        const uint parentNotify = 0x0210, create = 0x0001, windowPosChanged = 0x0047;
        bool childCreated = message == parentNotify && (wParam & 0xffff) == create;
        if (_moving || (message != windowPosChanged && !childCreated)) return;

        var bridge = FindWindowExW(panel, 0, BridgeClass, null);
        if (bridge == 0) return;
        // SetParent 可同步触发嵌套窗口消息，同一轮只遍历一次。
        _moving = true;
        try
        {
            MoveHiddenNotifications(bridge);
            for (nint input = FindWindowExW(bridge, 0, InputClass, null); input != 0;
                 input = FindWindowExW(bridge, input, InputClass, null))
                MoveHiddenNotifications(input);
        }
        finally { _moving = false; }
    }

    private void MoveHiddenNotifications(nint parent)
    {
        const int styleIndex = -16, childStyle = 0x40000000, visibleStyle = 0x10000000;
        for (nint helper = FindWindowExW(parent, 0, NotificationClass, null); helper != 0;)
        {
            nint next = FindWindowExW(parent, helper, NotificationClass, null);
            // 只移动本界面线程中隐藏的通知窗。保留它的 HWND 和消息队列，随主面板销毁。
            if ((GetWindowLongW(helper, styleIndex) & (childStyle | visibleStyle)) == childStyle &&
                GetWindowThreadProcessId(helper, out _) == GetCurrentThreadId())
                SetParent(helper, panel);
            helper = next;
        }
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern nint FindWindowExW(nint parent, nint after, string className, string? title);
    [DllImport("user32.dll", ExactSpelling = true)] private static extern int GetWindowLongW(nint hwnd, int index);
    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(nint hwnd, out uint pid);
    [DllImport("kernel32.dll")] private static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] private static extern nint SetParent(nint child, nint newParent);
}
