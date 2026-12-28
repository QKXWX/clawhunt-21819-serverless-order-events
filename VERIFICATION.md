# 验证记录

验证环境：Windows 11 x64，Python 3.12.14，无第三方依赖，离线运行。
验证日期：2026-12-28。

## 0. 一键复核

命令（在仓库根目录）：

```powershell
python scripts\verify_all.py
```

结果：四项预期全部通过，退出码 0。该脚本会依次执行下面的四项检查，并断言初始 workspace 的基础测试通过、初始 workspace 在 verifier 上失败、参考解通过、替代实现通过。

## 1. 初始 workspace 的基础测试

命令（在仓库根目录）：

```powershell
python -m unittest discover -s workspace/tests -t workspace -v
```

结果：`Ran 4 tests in 0.000s`，`OK`，退出码 0。初始遗留实现通过自带的 4 个基础用例。

## 2. 初始 workspace 跑独立 verifier

命令：

```powershell
python verifier\run.py --target workspace
```

结果（预期失败）：`Ran 13 tests`，`FAILED (failures=5, errors=6)`，退出码 1。初始实现缺少幂等、部分失败隔离、时区规范化和 store 注入，符合“初始状态在关键验收点失败”的设计。

## 3. 参考解跑 verifier

命令：

```powershell
python verifier\run.py --target solution
```

结果：`Ran 13 tests in 0.007s`，`OK`，退出码 0。13 个行为测试全部通过，包括随机批次与独立 oracle 的比对。

## 4. 替代正确实现跑 verifier

命令：

```powershell
python verifier\run.py --target verifier\alt_solution
```

结果：`Ran 13 tests in 0.007s`，`OK`，退出码 0。单文件类式实现与参考解内部结构不同，但通过同一套外部行为测试。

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
