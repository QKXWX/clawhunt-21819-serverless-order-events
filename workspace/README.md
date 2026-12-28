# 初始 workspace

这是待重构迁移的遗留实现。`order_events.handler.handler` 目前把所有逻辑放在一个同步函数里，使用进程内全局字典保存状态，没有使用 `order_events.store`，也没有正确处理重复投递与部分失败。

```powershell
# 在 workspace 目录下
python -m unittest discover -s tests -v
python run_demo.py
```

公开入口、输入输出契约和验收要求见仓库根目录的 [task.md](../task.md)。
