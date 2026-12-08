# 当前进度与待完成事项

**更新于 2026-12-08。** 当前开发预览版为 **1.6.0**，提供含运行环境的 Windows x64 便携版和可自行构建的源码版，各附独立校验文件。GitHub 默认分支 `main` 对应 **1.2.0 正式版**，四分页版本在 `feature/native-control-detachment` 上开发。[1.6.0 预览版下载](https://github.com/TreeNotBeeBee/Project_SellFish/releases/tag/v1.6.0-preview.1) · [1.2.0 正式版](https://github.com/TreeNotBeeBee/Project_SellFish/releases/tag/v1.2.0)

## 已交付

| 阶段 | 用户可用的功能 |
| --- | --- |
| 1.2 | 单窗口绑定，隐藏目标时一并隐藏其运行任务栏按钮，另有置顶、透明度、穿透、可区分左右修饰键的快捷键和迷你工具栏。[正式版](https://github.com/TreeNotBeeBee/Project_SellFish/releases/tag/v1.2.0) |
| 1.3 系列 | 增减透明度快捷键和各项快捷键清除、四分页、托盘找回、工作区边界、工具栏动作排序、点击选择和染色。[1.3.11 预览版](https://github.com/TreeNotBeeBee/Project_SellFish/releases/tag/v1.3.11-preview.12) |
| 1.4.0 至 1.4.2 | 进阶页改为颜色过滤，加入连续吸管和每色独立的范围、强度与删除，支持只保留选中颜色。[多色过滤](https://github.com/TreeNotBeeBee/Project_SellFish/releases/tag/v1.4.1-preview.2) · [反向选择](https://github.com/TreeNotBeeBee/Project_SellFish/releases/tag/v1.4.2-preview.3) |
| 1.4.3 | 修复 Windows 10 上使用豆包输入法时，快速切页和连续取色可能引起的面板空白及闪退。发行标签为 `v1.4.3-preview.4`，对应源码提交 `d87722e`。[修复与测试代码](https://github.com/TreeNotBeeBee/Project_SellFish/commit/d87722e2db48ad0710e37601b9b086911a7e3289) |
| 1.5.0 | 四项全局快捷键均支持左、右、中键、两个侧键、纵横滚轮和修饰键组合。录入时单按 Backspace 清除，已移除四行右侧的清除按钮。增加一条命令生成同版本便携包和源码包。[打包脚本](../pack-release.ps1) |
| 1.6.0 | 目标关闭后工具栏保持收起。「退出」快捷键可用键盘或鼠标录入，触发时请求关闭绑定窗口并退出 sell fish。[发行说明](https://github.com/TreeNotBeeBee/Project_SellFish/releases/tag/v1.6.0-preview.1) |

## 已有的验证记录

| 环境与对象 | 已观察到的结果 | 复查入口 |
| --- | --- | --- |
| 1.6.0，Windows 10 22H2 x64 | 初始和输入法工具栏在目标自行关闭后均保持尺寸、位置和工作焦点。键盘和鼠标均可触发退出。测试窗口收到关闭请求时已恢复原状态，保存提示可取消，同进程的另一窗口保留。未绑定时只退出工具。原生回归通过 61 项断言，涵盖标记失效时跳过关闭。 | [退出回归](../tests/exit_shortcut_smoke.py) · [原生回归](../tests/README-native.md) |
| 1.5.0，Windows 10 22H2 x64，两个独立测试窗口 | 用 Windows 标准输入事件验证九种鼠标输入、左／右键原生点击、拖动、侧键占用、细分与多刻度滚轮、右 Ctrl 组合、重复分配、点选与吸管优先、重启和 Backspace 清除。侧键与横滚由程序模拟输入。 | [鼠标回归](../tests/mouse_shortcut_smoke.py) |
| 1.5.0，键盘与面板 | 原有左右修饰键、透明度上下限、冲突回退、清空后重启通过。四个录入框对齐，两种迷你工具栏仍按设置显示零至四项。启用豆包输入法后，连续 16 轮启停吸管和切页仍可输入并正常退出。 | [键盘回归](../tests/shortcut_smoke.py) · [面板回归](../tests/mini_toolbar_smoke.py) · [吸管回归](../tests/picker_lifecycle_smoke.py) |
| 1.4.3 发行程序，Windows 10 22H2 x64，已启用豆包输入法 | 连续 64 轮快速切页、启动吸管、重复取色及 Esc 操作通过。重建旧版触发条件后，原 WinUI 内容窗口和输入法通知窗口均存活。随后能输入数值，吸管启用时退出也恢复了目标窗口。 | [切页与吸管回归](../tests/picker_lifecycle_smoke.py) · [发行说明](https://github.com/TreeNotBeeBee/Project_SellFish/releases/tag/v1.4.3-preview.4) |
| 同一发行程序，真实桌面 | 对八种颜色切换过滤与保留、编辑及删除规则后，像素和释放还原符合预期。主面板和两种迷你工具栏在工作区边缘及反复收起展开后仍可操作。 | [颜色面板](../tests/advanced_ui_smoke.py) · [工作区](../tests/work_area_smoke.py) · [工具栏](../tests/mini_toolbar_smoke.py) |
| 较早的 Windows 10 原生回归，2026-11-23 | 仓库保存了任务栏按钮随隐藏消失与恢复、透明度、点击命中、句柄复用拒绝和中断恢复的 JSON 结果。这份记录有独立时间戳。 | [原始结果](../tests/native-test-results.json) · [运行说明](../tests/README-native.md) |

## 待完成与待验证

| 状态 | 事项 | 如何判断完成 |
| --- | --- | --- |
| 待补实测 | Windows 11 的快速切页、反复取色和输入法切换 | 记录 Windows 构建号及实际输入法，用同一发行程序运行吸管压力用例，再核对数值输入、退出码及窗口还原。现有 64 轮记录来自 Windows 10。 |
| 待补实测 | 不同鼠标驱动的实体侧键与横向滚轮 | 在可输出 XBUTTON1/2 或水平滚轮消息的实体设备上录入，核对一次输入对应一次窗口动作。 |
| 待测量 | 大尺寸动态窗口叠加多条颜色规则时的性能 | 在同一设备、同一视频和窗口尺寸下比较关闭效果、单色和多色规则，记录分辨率、显卡、处理帧率和 CPU/GPU 占用，作为是否优化 GPU 读回路径的依据。 |
| 候选，未排期 | 扩充迷你工具栏的可选动作 | 目前有五种候选，最多勾选四项。新增哪种动作取决于实际使用需求。确定动作后再补行为、图标和旧配置验收。 |

独立任务栏代理、受保护的画面和目标程序的权限差异属于现有兼容边界。控件分离已结束试验。下次更新本页时，将新验证注明版本、环境和实际结果，即可和以上记录对照。[功能边界](REQUIREMENTS.md) · [决策原因](DECISIONS.md)
