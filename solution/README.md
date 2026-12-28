# 参考解说明

参考解把遗留的单体函数拆分为四层：

- `validation.py`：记录 body 的 JSON 解析、字段校验、时区规范化；
- `store.py`：实现 `apply` / `get_order` 的线程安全内存 store；
- `domain.py`：按输入顺序处理批次、隔离单条记录失败、统计并生成输出；
- `handler.py`：保持公开入口，优先使用 `context.store`，否则使用默认 store。

公开契约和验收要求见仓库根目录的 [task.md](../task.md)。在仓库根目录运行：

```powershell
python verifier\run.py --target solution
```
