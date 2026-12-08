# 重大决策及原因

本页记录已经进入项目的决定。每项说明当时要解决的问题、现在采用的做法，以及维护时需要考虑的代价。尚待验证的想法记在[进度与待办](PROGRESS.md)。

## 2026-11-23 · 用 C# 和 WinUI 3 维护独立桌面程序

原型讨论过 AutoHotkey（AHK）。项目确定要长期维护后，选择 C# 和 WinUI 3，以便在同一工程里管理 GUI、目标窗口身份、捕获资源与退出恢复。隐藏、置顶、穿透由 Win32 完成，单窗口视觉效果使用 Windows Graphics Capture 和 Win2D。发布方式选用 Windows x64 自包含压缩包，用户可直接解压运行，代价是包体包含运行时和 WinUI 组件。[首个可用基线](https://github.com/TreeNotBeeBee/Project_SellFish/commit/4afa56d3db57b60c3847e7ee50176de5fd18dd73) · [构建配置](../WindowPilot.csproj)

## 2026-11-23 · 固定一个目标，释放即还原

用户希望切到其他应用后仍能操作原来选中的窗口。每次绑定只保留一个带身份校验的快照。隐藏采用系统窗口隐藏操作，使普通窗口的运行任务栏按钮随之消失。下拉框的释放项和退出路径共用恢复逻辑。写前记录与 GUID 窗口属性让程序重启后有机会找回隐藏目标，也避免 HWND 被复用时误改其他窗口。独立任务栏代理仍受目标应用控制。[窗口服务](../WindowService.cs) · [任务栏与恢复验收](../tests/README-native.md)

## 2026-11-23 · 为自行重设透明度的窗口做背景合成

钉钉在鼠标移入时可能将自身 alpha 写回 100%，反复覆盖该值会在用户眼前交替显示亮暗两帧。程序为这种窗口以独立图层混合实时背景，保留原窗口的输入。普通窗口仍可直接设置原生 alpha。兼容路径需要额外的图层跟踪与叠放处理，相关回归同时观察真实屏幕颜色和点击落点。[实现提交](https://github.com/TreeNotBeeBee/Project_SellFish/commit/a61b615700d1fd1b8da846b98c34c83010d46d51) · [背景图层](../BackdropOpacityLayer.cs)

## 2026-11-27 · 主面板和工具栏共用 HWND

收起只改变现有面板的 XAML 内容与尺寸。界面在输入事件结束后切换，可避开原生焦点栈仍引用已收起控件的情况。两种形态自然共享绑定、主题、工具置顶和原分页。工具栏动作按稳定 ID 保存，样式仅决定图标外观，便于日后加入用户确实需要的动作。托盘和重复启动都能找回这个面板。[窗口与焦点改动](https://github.com/TreeNotBeeBee/Project_SellFish/commit/59ff8d4d548da9adfcdc984d910fcc4511543330) · [四项工具栏与分页改动](https://github.com/TreeNotBeeBee/Project_SellFish/commit/9d0f17bd606e6384bbb4e4efb3c9c18b2869d54a)

## 2026-11-25 至 11-27 · 结束控件分离试验

早期尝试过浏览器扩展连接网页，也做过通过 Windows UI Automation 分离原生控件的版本。网页方案增加了安装和配对步骤。用户试用中还遇到整段输出难以选中、实时更新不稳定、输入写回与原控件行为不一致。11 月 25 日桌面版移除了扩展依赖，11 月 27 日按用户要求移除控件分离，进阶页转向单窗口颜色过滤。当前版本的安装、测试与发布以桌面程序为交付物。[去除扩展依赖](https://github.com/TreeNotBeeBee/Project_SellFish/commit/f180dfd7054ce77e52cba803a6e04317adcca906) · [移除控件分离](https://github.com/TreeNotBeeBee/Project_SellFish/commit/3d2e410d3807aa9e656a2e015d94218d10554a09)

## 2026-11-30 · 用同一份颜色列表支持过滤和保留

每个颜色独立保存 RGB、范围和强度，统一对原始帧匹配。普通模式隐藏命中的颜色，反向模式保留命中的颜色。重叠处取最高强度，这样调换添加顺序不会改变结果。两种模式共用列表，切换后可以继续编辑原有规则。吸管读取当前屏幕像素，取色期间暂时停用本组过滤，便于再次选中先前已经透明的位置。[多色规则](https://github.com/TreeNotBeeBee/Project_SellFish/commit/9c93acea7a3dc9a82b34b839b0d48ba6c216aaf0) · [反向选择](https://github.com/TreeNotBeeBee/Project_SellFish/commit/ea11a67c0d9be93de367023c8f9a67bf10b8e453)

## 2026-12-01 · 将 Windows 10 输入法兼容处理限定在面板内部

快速切页和反复使用吸管时，豆包输入法偶尔将隐藏通知 HWND 建在 WinUI 的输入区域下。WinUI 随后销毁内容窗口，进程仍可能存活，下一次调整大小或焦点才表现为闪退。兼容处理只在 Windows 10 检查本面板、同一 UI 线程里指定类名的隐藏子窗，在 WinUI 校验前把它移到主面板下，保留原通知 HWND 和消息队列。以后升级 WinUI 或遇到其他输入法时，应根据该环境的现场记录重新判断适用范围。[修复提交](https://github.com/TreeNotBeeBee/Project_SellFish/commit/d87722e2db48ad0710e37601b9b086911a7e3289) · [兼容实现](../PanelImeNotifications.cs) · [复现用例](../tests/picker_lifecycle_smoke.py)

## 2026-12-03 · 在同一录入框支持鼠标和键盘

四个动作共用一种快捷键配置，录入键盘、鼠标或滚轮后立即保存，按 Backspace 清除。鼠标输入可以带左右修饰键。单独绑定左、右键时将事件继续传给原窗口，并在松开时区分单击与拖动，让用户仍能操作桌面。已匹配的侧键、中键、滚轮和带修饰键的点击由 sell fish 接收，以免同时触发浏览器后退、缩放等动作。高精度滚轮按每 120 单位累计一个动作。[鼠标路由](../ShortcutEditor.Mouse.cs) · [Windows 滚轮消息](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-mousewheel)

## 2026-12-03 · 每次发布提供源码和自包含便携包

日常使用者完整解压便携包即可开始使用。开发者可单独取得同一版源码，按锁文件还原依赖。统一打包脚本从工程读取版本号，同时产出两个命名明确的 ZIP 和各自的 SHA-256，便于从同一标签复查源码、程序和依赖。[发布脚本](../pack-release.ps1)

## 2026-12-08 · 由目标窗口处理退出请求

自定义「退出」先恢复窗口，再发送 Windows 的正常关闭消息，以便目标显示保存提示，也能保留同进程的其他窗口。该快捷键初始留空，用户录入后生效。右上角 × 用于恢复目标并退出工具。状态提示在当前面板内更新，目标退出时，用户收起的工具栏留在原处。[窗口服务](../WindowService.cs) · [Windows 关闭消息](https://learn.microsoft.com/windows/win32/winmsg/wm-close)
