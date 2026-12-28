# 验证记录

- 环境：Windows 11 x64（Windows NT 10.0.26300.0），Python 3.12.14，无第三方依赖，离线运行。
- 记录日期：2026-12-28。
- 命令实际执行捕获的原始输出保存在 [verification/](verification/)；命令与退出码见 [verification/exit_codes.json](verification/exit_codes.json)。

## 0. 一键复核

命令（在仓库根目录）：

```powershell
python scripts\verify_all.py
```

实际输出（原文见 [verification/verify_all.txt](verification/verify_all.txt)）：

```text
[PASS] initial workspace basic tests pass (exit 0)
[PASS] initial workspace fails advanced verifier (exit 1)
[PASS] reference solution passes verifier (exit 0)
[PASS] alternative correct implementation passes verifier (exit 0)
All verification expectations met.
```

退出码：0。

## 1. 初始 workspace 的基础测试

命令：

```powershell
python -m unittest discover -s workspace/tests -t workspace -v
```

实际运行结果：`Ran 4 tests`，`OK`，退出码 0。原始输出见 [verification/workspace_basic.txt](verification/workspace_basic.txt)。

## 2. 初始 workspace 跑独立 verifier

命令：

```powershell
python verifier\run.py --target workspace
```

实际运行结果：`Ran 13 tests`，`FAILED (failures=5, errors=6)`，退出码 1。原始输出见 [verification/workspace_verifier.txt](verification/workspace_verifier.txt)（其中本机绝对路径已脱敏为 `<repo>` / `<python>`，其余输出保持原样）。

说明：初始遗留实现没有实现幂等去重、部分失败隔离、时区规范化和 `context.store` 注入，因此这些高级验收用例失败；这是基准题初始状态的实际测试结果，不是运行环境或命令错误。

## 3. 参考解跑 verifier

命令：

```powershell
python verifier\run.py --target solution
```

实际运行结果：`Ran 13 tests`，`OK`，退出码 0。原始输出见 [verification/solution_verifier.txt](verification/solution_verifier.txt)。

## 4. 替代正确实现跑 verifier

命令：

```powershell
python verifier\run.py --target verifier\alt_solution
```

实际运行结果：`Ran 13 tests`，`OK`，退出码 0。原始输出见 [verification/alt_verifier.txt](verification/alt_verifier.txt)。单文件类式实现与参考解内部结构不同，但通过同一套外部行为测试。

## 5. 覆盖的关键行为

- 基础 charge/refund 聚合、多订单隔离；
- 同一 `event_id` 在批次内和跨调用重试中的幂等；
- 不同时区偏移的 UTC 规范化与最新时间选择；
- 非法 JSON、缺字段、未知类型、非法金额（含 bool）、无时区时间等部分失败隔离；
- 无效记录不占用 `event_id`；
- `store.apply` 抛异常时只影响对应记录；
- 失败 `messageId` 去重；
- 默认内存 store 在未传 `context.store` 时跨调用保持状态；
- 空白标识符与缺失 `messageId` 的边界处理；
- 随机生成 80 条混合批次与独立 oracle 的完整结果比对；
- 初始 workspace 失败、参考解通过、替代实现通过。
