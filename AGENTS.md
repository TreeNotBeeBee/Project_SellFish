# sell fish 协作入口

`main` 当前保留 1.2.0 正式版的源码和使用说明。接手前先用 `git status --short --branch` 确认分支。有四个分页、吸管、多色过滤或系统托盘的任务对应当前预览版，开发分支为 `feature/native-control-detachment`。[预览版开发规范](https://github.com/TreeNotBeeBee/Project_SellFish/blob/feature/native-control-detachment/AGENTS.md) · [进度与待办](https://github.com/TreeNotBeeBee/Project_SellFish/blob/feature/native-control-detachment/docs/PROGRESS.md)

维护 1.2.0 时，以本分支的 README、项目文件和测试为准。一个实例只绑定一个外部窗口。涉及隐藏、置顶、透明度或穿透的改动，要在临时目标上检查释放和退出还原。UI 测试沿用项目提供的隔离配置。修改依赖时先核对官方稳定版本、Windows 兼容性和许可，并记录实际通过的验证。[本版使用与构建说明](README.md) · [原生窗口测试](tests/README-native.md)
