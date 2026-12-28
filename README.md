# Serverless 订单事件处理器：重构迁移基准题

这是一个中等难度的 Serverless 函数重构迁移基准题，包含任务说明、初始工程、参考解、独立 verifier 和一个结构不同的替代正确实现。全部代码与数据为原创/合成，只使用 Python 3.12 标准库与 `unittest`，零第三方依赖，可在本地离线复现。

## 目录结构

```text
.
├── task.md                 # 给候选人的完整任务说明
├── VERIFICATION.md         # 本地验证记录（命令、结果、覆盖范围）
├── verification/           # 实际命令的原始输出与退出码
├── workspace/              # 初始工程（遗留实现 + 基础测试）
├── solution/               # 参考解（通过 verifier）
├── verifier/               # 独立验收测试与替代正确实现
│   └── alt_solution/       # 结构不同的正确实现（通过 verifier）
├── scripts/verify_all.py   # 一键复核全部四项预期结果
├── LICENSE
└── SOURCES.md
```

## 环境

- Python 3.12（已在 3.12.14 上验证）
- 不需要安装任何第三方依赖

## 验证命令

在仓库根目录执行（使用 Python 3.12）：

```powershell
# 0. 一键复核四项预期结果（推荐）
python scripts\verify_all.py

# 1. 初始工程自带的基础测试（应通过）
python -m unittest discover -s workspace/tests -t workspace -v

# 2. 初始工程跑 verifier（应失败，体现待完成的重构迁移目标）
python verifier\run.py --target workspace

# 3. 参考解跑 verifier（应全部通过）
python verifier\run.py --target solution

# 4. 替代正确实现跑 verifier（应全部通过）
python verifier\run.py --target verifier\alt_solution
```

## 设计要点

- **公开契约不变**：入口仍是 `order_events.handler.handler(event, context=None)`，输入 SQS 风格批次事件，输出汇总结果与 `batchItemFailures`。
- **幂等**：`event_id` 在同一 store 中只生效一次；重试/重复投递不重复计数。
- **部分失败**：单条记录格式错误、字段非法或 store 异常不会中断其他记录；失败项以 `batchItemFailures` 返回。
- **时间规范化**：带时区的 `occurred_at` 统一转为 UTC，输出固定格式 `YYYY-MM-DDTHH:MM:SSZ`。
- **可测试性**：handler 使用 `context.store` 注入的存储；store 协议为 `apply(...) -> bool` 与 `get_order(...) -> dict | None`。
- **反规避**：verifier 使用随机生成的订单/事件与独立 oracle 比对，并覆盖多种正确实现；初始遗留实现无法通过。

## 来源与许可

全部代码与合成数据为本单原创，采用 MIT 许可。详见 [SOURCES.md](SOURCES.md) 与 [LICENSE](LICENSE)。
