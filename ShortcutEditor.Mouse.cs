using System.Runtime.InteropServices;
using System.Text.Json.Serialization;
using Windows.Foundation;

namespace WindowPilot;

[JsonConverter(typeof(JsonStringEnumConverter<MouseInput>))]
internal enum MouseInput { None, Left, Right, Middle, X1, X2, WheelUp, WheelDown, WheelLeft, WheelRight }

internal sealed partial class ShortcutEditor
{
    private readonly record struct MouseStroke(MouseInput Input, bool Down = false, int Delta = 0)
    {
        internal static MouseStroke Decode(nuint message, nint data)
        {
            // MSLLHOOKSTRUCT.mouseData 的高位字对滚轮是有符号位移，对侧键是 XBUTTON1/2。
            short high = (short)(Marshal.ReadInt32(data, 8) >> 16);
            return message switch
            {
                0x0201 or 0x0202 => new(MouseInput.Left, message == 0x0201),
                0x0204 or 0x0205 => new(MouseInput.Right, message == 0x0204),
                0x0207 or 0x0208 => new(MouseInput.Middle, message == 0x0207),
                0x020B or 0x020C when high is 1 or 2 => new(high == 1 ? MouseInput.X1 : MouseInput.X2, message == 0x020B),
                0x020A when high != 0 => new(high > 0 ? MouseInput.WheelUp : MouseInput.WheelDown, Delta: high),
                0x020E when high != 0 => new(high > 0 ? MouseInput.WheelRight : MouseInput.WheelLeft, Delta: high),
                _ => default
            };
        }
    }

    private sealed record MousePress(Binding Binding, Shortcut Shortcut, string? Target, EffectNative.Point Start, bool Consume)
    {
        internal bool Dragged { get; set; }
    }

    private sealed class WheelSteps
    {
        private Shortcut? _shortcut;
        private string? _target;
        private int _remainder;

        internal int Take(Shortcut shortcut, string target, int delta)
        {
            // 高精度滚轮可分多次报告一个刻度。方向、修饰键、绑定或目标变化时单独计数。
            if (!ReferenceEquals(_shortcut, shortcut) || _target != target) _remainder = 0;
            _shortcut = shortcut;
            _target = target;
            int total = _remainder + Math.Abs(delta);
            _remainder = total % 120;
            return total / 120;
        }

        internal void Reset() { _shortcut = null; _target = null; _remainder = 0; }
    }

    private readonly Dictionary<MouseInput, MousePress> _mousePresses = [];
    private readonly WheelSteps _verticalWheel = new(), _horizontalWheel = new();
    private readonly int _dragWidth = Math.Max(1, GetSystemMetrics(68)), _dragHeight = Math.Max(1, GetSystemMetrics(69));
    private Rect _recordingBounds;

    private void ResetWheelSteps() { _verticalWheel.Reset(); _horizontalWheel.Reset(); }

    private nint ObserveMouse(int code, nuint message, nint data)
    {
        if (code >= 0 && !_disposed)
        {
            if (message == 0x0200 && _mousePresses.Count != 0)
            {
                var point = Marshal.PtrToStructure<EffectNative.Point>(data);
                foreach (var press in _mousePresses.Values)
                    if (IsDrag(press.Start, point)) press.Dragged = true;
            }
            else if (message is >= 0x0201 and <= 0x020E)
            {
                _gesture.CancelTap();
                var stroke = MouseStroke.Decode(message, data);
                if (stroke.Input != MouseInput.None && HandleMouse(stroke, Marshal.PtrToStructure<EffectNative.Point>(data)))
                    return 1;
            }
        }
        return CallNextHookEx(0, code, message, data);
    }

    private bool IsDrag(EffectNative.Point start, EffectNative.Point end) =>
        Math.Abs((long)end.X - start.X) >= _dragWidth || Math.Abs((long)end.Y - start.Y) >= _dragHeight;

    private bool HandleMouse(MouseStroke stroke, EffectNative.Point point)
    {
        if (stroke.Delta == 0)
        {
            if (!stroke.Down) return ReleaseMouseButton(stroke.Input, point);
            if (_mousePresses.TryGetValue(stroke.Input, out var held)) return held.Consume;
        }

        if (_editing is { } editing)
        {
            if (GetForegroundWindow() != _hwnd || _finishing || _candidate != null) return false;
            if (OverPanel(point) && !OverRecordingField(editing, point)) return false;
            var selected = new Shortcut(Shortcut.ModifierFamilies(_gesture.Held), 0, _gesture.Held, stroke.Input);
            if (stroke.Delta != 0) ScheduleFinish(editing, selected);
            else
            {
                _candidate = selected;
                _mousePresses.Add(stroke.Input, new(editing, selected, null, point, true));
            }
            return true;
        }

        var wheel = stroke.Input is MouseInput.WheelLeft or MouseInput.WheelRight ? _horizontalWheel : _verticalWheel;
        foreach (var binding in _bindings)
        {
            if (binding.ActiveValue is not { } shortcut || shortcut.Mouse != stroke.Input) continue;
            bool modifiersMatch = shortcut.Sides == 0
                ? shortcut.Modifiers == Shortcut.ModifierFamilies(_gesture.Held) : shortcut.Sides == _gesture.Held;
            if (!modifiersMatch || !binding.ActionControl.IsEnabled) continue;
            if (_shortcutContext() is not { } target || OverPanel(point)) break;
            if (stroke.Delta != 0)
            {
                int steps = wheel.Take(shortcut, target, stroke.Delta);
                if (steps != 0) QueueActivation(binding, target, steps);
                return true;
            }
            // 单独的左右键要保留桌面的普通点击和拖动。其余已分配的组合占用该次输入。
            bool consume = shortcut.Modifiers != 0 || stroke.Input is not (MouseInput.Left or MouseInput.Right);
            _mousePresses.Add(stroke.Input, new(binding, shortcut, target, point, consume));
            return consume;
        }
        if (stroke.Delta != 0) wheel.Reset();
        return false;
    }

    private bool ReleaseMouseButton(MouseInput input, EffectNative.Point point)
    {
        // 打开录入框的左键按下发生在 Begin 之前，忽略它的释放。只有成对的按下和释放才能提交。
        if (!_mousePresses.Remove(input, out var press)) return false;
        if (press.Target == null)
        {
            if (_editing == press.Binding && ReferenceEquals(_candidate, press.Shortcut) && !_finishing)
                ScheduleFinish(press.Binding, press.Shortcut);
        }
        else if (!press.Dragged && !IsDrag(press.Start, point) && _editing == null &&
            ReferenceEquals(press.Binding.ActiveValue, press.Shortcut) && _shortcutContext() == press.Target && !OverPanel(point))
            QueueActivation(press.Binding, press.Target);
        ReleaseUnusedHooks();
        return press.Consume;
    }

    private bool OverPanel(EffectNative.Point point)
    {
        var hit = WindowFromPoint(point);
        return hit != 0 && GetAncestor(hit, 3 /* GA_ROOTOWNER */) == _hwnd;
    }

    private bool OverRecordingField(Binding binding, EffectNative.Point point)
    {
        double scale = binding.Field.XamlRoot?.RasterizationScale ?? 1;
        return ScreenToClient(_hwnd, ref point) && _recordingBounds.Contains(new Point(point.X / scale, point.Y / scale));
    }

    [DllImport("user32.dll")] private static extern nint WindowFromPoint(EffectNative.Point point);
    [DllImport("user32.dll")] private static extern nint GetAncestor(nint hwnd, uint flags);
    [DllImport("user32.dll")] private static extern bool ScreenToClient(nint hwnd, ref EffectNative.Point point);
    [DllImport("user32.dll")] private static extern int GetSystemMetrics(int index);
}
