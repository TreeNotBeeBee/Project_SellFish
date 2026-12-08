# sell fish · AI 协作与开发规范

本文件适用于当前开发分支的整个源码目录。产品名和可执行文件名为 `sell fish` 和 `sell fish.exe`，命名空间及配置目录沿用 `WindowPilot`。和用户沟通、写界面提示及项目文档时使用中文。

## 接手任务

1. 从仓库根目录执行 `git status --short --branch`，确认分支、已有改动以及要处理的版本。四分页和多色过滤位于 `feature/native-control-detachment`。`main` 的 1.2.0 使用较早的单页面板。构建指定发行包时检出相应标签。[版本与进度](docs/PROGRESS.md)
2. 按用户描述找到对应的验收行为，从该控件、快捷键或托盘操作一路追到实际修改窗口的代码。修缺陷时记录系统版本、目标窗口类型、操作顺序、看到的现象和预期结果。保留工作区已有的修改。[功能需求](docs/REQUIREMENTS.md) · [模块与调用关系](docs/ARCHITECTURE.md)
3. 沿用项目现有实现。原生句柄校验、焦点切换、输入钩子的清理、颜色规则的合并等位置要用简短注释说明原因。界面变动同时检查键盘、迷你工具栏和自动化入口是否也调用了相同的操作。

## 修改时保留的行为

- **窗口绑定与恢复。** 列表和点选共用 `WindowService` 的目标校验。修改外部窗口时使用它的快照、身份标记和恢复流程。恢复受阻时要保留未完成的项目，已有的隐藏目标仍应有找回路径。
- **界面与输入。** 全面板和工具栏复用同一主窗口。处理 WinUI 输入回调时，让本次回调返回后再执行会移除焦点控件的布局切换。点选会话离开对应分页、收起、释放或关闭时要结束，排队的结果须核对绑定和会话身份。
- **配置兼容。** 修改快捷键格式或工具栏动作时覆盖老配置。清空快捷键后重启仍应为空，旧的通用修饰键保留两侧可用的含义。工具栏保留有效动作、顺序和空列表。
- **依赖选择。** 复现已有发行包时采用 `global.json`、项目文件及锁文件。引入或升级 SDK、运行时或库前，先核对官方发行记录与 NuGet 的稳定版本，比较 Windows 兼容范围、许可证和适配成本。选择较旧版本时，在决策记录写明具体原因和可重新评估的条件。[.NET 官方发行索引](https://builds.dotnet.microsoft.com/dotnet/release-metadata/releases-index.json) · [Windows App SDK 发布渠道](https://learn.microsoft.com/windows/apps/windows-app-sdk/release-channels) · [NuGet](https://www.nuget.org/)

## 构建与选择验证

`.\build.ps1` 在 Windows x64 上按锁文件发布自包含程序。其参数 `-DotnetPath`、`-PackagesPath`、`-ArtifactsPath` 和 `-OutputPath` 可用于现有的 SDK、缓存或独立输出目录。下面的例子使用默认输出路径。交互测试用带 Tk 的 Windows Python、`pywinauto` 和 `pywin32`，使用鼠标和键盘的用例在空闲桌面上依次运行。

```powershell
.\build.ps1
$app = (Resolve-Path '.\dist\WindowPilot-win-x64\sell fish.exe').Path
```

| 改动范围 | 从项目根目录运行的验证 |
| --- | --- |
| 目标身份、隐藏、置顶、穿透和释放还原 | `dotnet run --project .\tests\NativeTests.csproj -c Release`。[原生测试覆盖范围](tests/README-native.md) |
| 捕获、图层、像素或颜色合成 | `.\tests\Run-EffectsProbe.ps1` 检查 GPU 输出、实际屏幕像素、输入命中和遮挡。[图像探针说明](tests/EffectsProbe/README.md) |
| 基础页、点击选择或染色 | 按改动运行 `tests/ui_smoke.py`、`tests/window_picker_smoke.py`、`tests/tint_ui_smoke.py`。 |
| 快捷键与录入框 | 在同一输入桌面依次运行 `python -X utf8 tests/shortcut_smoke.py "$app"`、`python -X utf8 tests/mouse_shortcut_smoke.py "$app"` 和 `python -X utf8 tests/exit_shortcut_smoke.py "$app"`。退出用例用同一进程的两个临时窗口核对关闭范围、恢复顺序和工具栏状态。 |
| 多色规则、吸管或切页 | `python -X utf8 tests/advanced_ui_smoke.py "$app"`，以及 `python -X utf8 tests/picker_lifecycle_smoke.py "$app" --cycles 64`。在实际启用豆包输入法的 Windows 10 上加 `--require-ime`，可以重建已知触发条件。 |
| 工具栏、显示器边界或托盘 | `python -X utf8 tests/mini_toolbar_smoke.py "$app" --drag`、`python -X utf8 tests/work_area_smoke.py "$app"`、`python -X utf8 tests/tray_smoke.py "$app" --shell-click` |

使用测试创建的临时目标。面板测试通过 `WINDOWPILOT_PROFILE_DIR` 隔离设置、恢复记录及实例互斥量。手工复现时也可以为测试进程指定独立目录，避免使用日常运行的实例。验证闪退时同时确认面板还能输入、进程退出码正常、目标窗口得到恢复。

## 文档与交付

使用方式变了就改 README，验收行为变了就改需求，模块边界变了就改架构。会影响后续维护的取舍记入决策，并在进度中更新实际验证环境与遗留项。纯文档提交检查相对链接、截图、命令、版本和分支是否一致。[重大决策](docs/DECISIONS.md) · [当前进度](docs/PROGRESS.md)

运行 `.\pack-release.ps1` 一次生成 Windows x64 自包含便携版、同版本源码版和各自的 `.sha256` 文件。便携包取自发布清单。从仓库打包时，源码包只收集 Git 跟踪的工作目录文件，验收时与同一标签的跟踪清单对照。用解压后的程序测试，并在独立目录从交付的源码重新构建。上传前核对程序版本与源码提交。
