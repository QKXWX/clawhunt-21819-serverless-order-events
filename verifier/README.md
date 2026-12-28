# Verifier

独立验收测试，按 `task.md` 的公开契约进行外部行为断言，不依赖参考解的内部模块结构。

## 运行

在仓库根目录：

```powershell
python verifier\run.py --target workspace             # 预期失败
python verifier\run.py --target solution              # 预期全部通过
python verifier\run.py --target verifier\alt_solution # 预期全部通过
```

`run.py` 通过 `ORDER_EVENTS_TARGET_ROOT` 指定被测的 `order_events` 包；每个目标在独立的 `unittest` 进程中运行，避免模块缓存串扰。

## 覆盖范围

- 空批次与基础聚合（charge/refund、多订单）
- `event_id` 在批次内、跨调用、重试场景下的幂等
- 不同时区偏移的规范化与最新时间选择
- 坏 JSON、缺字段、未知类型、非法金额（含 bool）、无时区时间等部分失败隔离
- 无效记录不占用 `event_id`
- `store.apply` 异常只影响对应记录
- 相同失败 `messageId` 去重
- 非 list `Records` / 非 dict event 的 `ValueError`
- 随机生成批次与独立 oracle 的完整结果比对（防止硬编码）

## 替代正确实现

`alt_solution/order_events` 是单文件、类式结构的另一种正确实现，与参考解不共享模块；它必须通过同一套 verifier，证明测试没有绑定某一种内部实现。
