# 软件架构与模块关系

sell fish 是一个 Windows x64 桌面进程。WinUI 3 显示控制面板，Win32 负责操作外部窗口，Windows Graphics Capture 和 Win2D 用于单窗口颜色效果。主面板和迷你工具栏共享一个 HWND（原生窗口句柄）。一次绑定只有一个目标，它可以有多条颜色规则。[产品行为](REQUIREMENTS.md)

1.6.0 的构建基线是 .NET SDK 11.0.100、WinUI 包 2.7.0、Win2D 1.4.0 和 Windows SDK BuildTools 10.0.28000.3231。SDK 允许同一功能带内的稳定补丁版本，NuGet 依赖由锁文件固定。[SDK 选择](../global.json) · [项目文件](../WindowPilot.csproj) · [NuGet 锁文件](../packages.lock.json)

## 从界面到目标窗口

```mermaid
flowchart TD
    App["App / AppProfile"] --> Main["MainWindow"]
    Tray["NotificationAreaIcon"] --> Compact["CompactWindow / MiniToolbar"]
    Main --> Tray
    Main --> Compact
    Keys["ShortcutEditor"] --> Main
    Main --> Picker["ScreenPicker"]
    Picker -->|点选结果| Main
    Main --> WS["WindowService"]
    WS -->|绑定、隐藏、置顶、穿透、还原| Target["目标 HWND"]
    WS -->|原始状态和待恢复项| Journal["recovery.json"]
    WS --> Back["BackdropOpacityLayer"]
    Main --> Fx["EffectSession"]
    Target -->|捕获原始帧| Fx
    Fx --> Mask["ColorKeyEffects / Win2D"]
    Mask --> Overlay["NativeEffectOverlay"]
    Overlay --> Display["桌面上的目标位置"]
    Back --> Display
```

图中从捕获帧到叠加层的箭头表示图像流。`EffectSession` 持有颜色规则的效果图、渲染目标和叠加层。实际键盘与鼠标命中仍由原窗口及其穿透状态决定。

| 模块 | 职责与边界 |
| --- | --- |
| 启动与找回 | `AppProfile` 计算配置路径和实例互斥量。`App` 启动主面板，重复启动时通知已有实例。托盘单击和重复启动都通向 `CompactWindow.RevealPanel`。[配置与单实例](../AppProfile.cs) · [启动入口](../App.xaml.cs) · [托盘](../NotificationAreaIcon.cs) |
| 面板协调 | `MainWindow` 持有绑定服务、效果会话和用户请求的不透明度。按钮、迷你动作和快捷键走相同的窗口动作。四个分页位于 XAML，分页切换、面板置顶、颜色规则和百分比提交分别放在局部类中。[面板布局](../MainWindow.xaml) · [窗口动作](../MainWindow.xaml.cs) · [分页与设置](../MainWindow.Advanced.cs) · [百分比输入](../MainWindow.PercentageInput.cs) |
| 窗口身份和原生状态 | `WindowService` 负责枚举、重新核验、绑定、可见性、置顶、透明度、穿透及恢复。窗口的 GUID 标记用于防止把旧快照还原到复用同一 HWND 的新窗口。[窗口服务](../WindowService.cs) |
| 点选与快捷键 | `ScreenPicker` 返回顶层窗口或屏幕像素。`ShortcutEditor` 负责五项绑定、录入、系统键盘注册、左右修饰键与冲突回滚。鼠标钩子解码按键和滚轮，在松键或累计一个滚轮刻度后投递动作。执行前复核当前绑定标记与动作可用性。取色、选窗及面板自身操作优先。[点选](../ScreenPicker.cs) · [快捷键](../GlobalShortcut.cs) · [鼠标路由](../ShortcutEditor.Mouse.cs) |
| 外观和迷你工具栏 | `CompactWindow` 调整同一 HWND 的布局、拖动和尺寸，`WorkAreaBounds` 提供显示器可用区域。`MiniToolbarSettings` 保存样式和动作顺序，`MiniToolbar` 和 `ImeToolbar` 呈现动作。Windows 10 豆包输入法通知窗口的处理集中在 `PanelImeNotifications`。[面板](../CompactWindow.cs) · [工作区](../WorkAreaBounds.cs) · [工具栏配置](../MiniToolbarSettings.cs) · [动作呈现](../MiniToolbar.cs) · [工具栏布局](../ImeToolbar.xaml) · [输入法兼容](../PanelImeNotifications.cs) |

## 绑定、隐藏与恢复

1. **绑定。** 下拉框或点选返回 `WindowTarget`。`Bind` 再次校验 HWND、PID、窗口线程和类名，有进程启动时间时一并校验。自身窗口、桌面、任务栏和工具窗在选择阶段被排除。绑定成功后设置唯一的窗口属性并保存原始状态。
2. **改变状态。** 例如隐藏时，`MainWindow.SwitchVisibility` 先停止颜色效果，`WindowService.SetHidden` 记录当时的窗口放置状态并写入恢复记录，再调用原生隐藏操作。再次显示时按隐藏前的普通、最小化或最大化状态恢复，并重新应用本次绑定的视觉选项。
3. **释放与重启。** 释放先取消取色和待提交输入，停止图层，再由 `WindowService.Release` 分项恢复。恢复先处理可见性，失败项留在记录中，下次可重试。恢复成功后移除窗口标记并清空记录内容。重启只对身份和标记仍匹配的目标执行恢复。[窗口与恢复实现](../WindowService.cs) · [恢复测试](../tests/README-native.md)
4. **同时退出目标和工具。** 只有「退出」快捷键调用 `Release(closeTarget: true)`。服务在恢复成功后再次核验窗口及其绑定标记，用 `PostMessageW(WM_CLOSE)` 向该窗口发送一次关闭请求，然后清除恢复记录。目标自行处理保存提示。若系统拒绝投递且目标仍有效，面板保留绑定并提示失败。目标自行关闭时，刷新流程释放绑定并更新状态，工具栏保持当前形态。[Windows 关闭消息](https://learn.microsoft.com/windows/win32/winmsg/wm-close)

## 颜色和不透明度

颜色处理顺序为 **目标原帧 → 多色过滤或保留 → 反色 → 灰度 → 染色 → 整体不透明度**。所有颜色都与原帧比较。对一个像素，令 `w` 为命中规则里的最大强度（0 至 1），无命中时 `w = 0`。普通模式保留原 alpha 的 `1 − w`，反向模式保留 `w`。空列表跳过颜色规则，继续执行后续效果。在保留模式下，若列表非空且所有强度为 0，整个目标会透明。[颜色规则](../ColorKeyEffects.cs) · [界面中的规则与吸管](../MainWindow.ColorKeys.cs)

`EffectSession` 使用自由线程帧池接收捕获帧，再交给 UI 调度队列渲染。停止或更换会话时，调度队列通过会话序号识别并丢弃旧帧。保留的最近原帧允许静态窗口在用户修改滤镜时立即重绘。结果从 GPU 读回内存，由 `NativeEffectOverlay` 更新独立的分层窗口，该窗口允许鼠标穿过且不抢焦点。目标被其他窗口遮挡时，叠加层也要保持相同的叠放关系。[捕获与合成](../EffectSession.cs) · [叠加层](../NativeEffectOverlay.cs) · [按 HWND 捕获的官方接口](https://learn.microsoft.com/en-us/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow)

仅调不透明度时，通常直接设置目标的分层窗口 alpha。启用颜色效果时，常规路径把目标留在 1/255 的 alpha 以接收输入，由叠加层显示效果。对于会重设自身 alpha 的窗口，`BackdropOpacityLayer` 借助 Windows 放大镜控件按 1∶1 混合实时背景。两个图层协调叠放，避免把效果图再次当作背景。高分辨率动态画面的 GPU 读回是目前的性能成本。[背景混合](../BackdropOpacityLayer.cs) · [像素与输入验证](../tests/EffectsProbe/README.md)

## 状态放在哪里

| 生命周期 | 内容 |
| --- | --- |
| 当前绑定 | 目标身份、请求的不透明度、反色、灰度、染色、颜色规则及模式。隐藏和再次显示沿用本次选择，释放或重新绑定会清理视觉选项。 |
| 用户设置 | 默认目录 `%LOCALAPPDATA%\WindowPilot`。`theme.txt`、`tool-topmost.txt` 保存主题与工具置顶，`mini-appearance.json` 保存工具栏样式和顺序。五项快捷键各有 JSON 文件，退出使用 `exit-shortcut.json`，缺省时留空。鼠标绑定含 `Mouse` 枚举名，键盘沿用既有格式，显式 `null` 表示清空。旧 `mini-toolbar.json` 仍参与迁移。 |
| 异常恢复 | `recovery.json` 保存身份、窗口标记、原状态和待还原项。通过临时文件写入、刷新和替换，避免留下半写的 JSON。 |
| 测试实例 | 环境变量 `WINDOWPILOT_PROFILE_DIR` 可指定独立目录。该路径也参与互斥量命名，使测试能与日常实例并行运行。 |

回归时要观察原始 HWND 的可见性、焦点、命中和屏幕像素。WinUI 子窗口提前销毁时，进程仍可能存活。测试因此会在连续切页后输入数值，并核对原内容窗口和退出码。[切页与取色回归](../tests/picker_lifecycle_smoke.py)
