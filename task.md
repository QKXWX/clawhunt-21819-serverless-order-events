# 任务：将订单事件处理 Serverless 函数重构迁移为幂等、可重试的处理器

## 背景

`workspace/order_events` 中的 `handler` 是早期快速上线的遗留实现：它在一个同步函数里完成 JSON 解析、字段校验、去重、汇总和响应拼装，直接使用进程内全局字典保存订单状态。上线后出现了几类问题：

1. **重试重复计数**：Serverless 平台可能至少投递一次；同一条 `event_id` 在批次内或跨调用重试时会重复计入订单金额。
2. **部分失败处理错误**：单条记录格式错误或字段非法时，整个批次抛异常，无法返回 SQS 风格的部分失败结果。
3. **时间比较不可靠**：`occurred_at` 可能带不同时区偏移，直接按字符串比较会选错最新事件。
4. **难以测试**：状态和依赖耦合在模块全局变量里，无法注入存储、无法稳定回归测试。

你的任务是在**不改变公开输入输出契约**的前提下，将遗留实现重构迁移为一个幂等、可重试、可测试的 Serverless 事件处理器，并补齐测试。

## 公开入口与依赖注入

`order_events` 包必须导出：

```python
def handler(event: dict, context: object | None = None) -> dict: ...
```

- `event`：SQS 风格批次事件，见下文。
- `context`：可选对象。若 `context` 带有 `store` 属性，**必须使用该 store** 完成持久化与幂等；否则使用包内默认的内存 store（同一进程内跨调用保持状态）。
- `store` 协议（verifier 会注入自己的实现）：

```python
class Store:
    def apply(
        self,
        event_id: str,
        order_id: str,
        event_type: str,       # "charge" | "refund"
        amount_cents: int,     # 正整数
        occurred_at: str,      # 已规范化的 UTC 时间，见下文
    ) -> bool:
        """原子地应用事件。首次见到 event_id 时应用并返回 True；
        若 event_id 已处理过则不做任何修改并返回 False。"""

    def get_order(self, order_id: str) -> dict | None:
        """返回订单当前状态副本：{"net_cents": int, "event_count": int,
        "last_event_at": str}；不存在返回 None。"""
```

`store.apply` 可能抛出异常（例如临时存储故障）；这种错误必须作为**单条记录失败**处理，不能让整批中断。

## 输入契约

```json
{
  "Records": [
    {
      "messageId": "msg-001",
      "body": "{\"event_id\":\"evt-1\",\"order_id\":\"ord-1\",\"type\":\"charge\",\"amount_cents\":1500,\"occurred_at\":\"2026-01-01T08:00:00+08:00\"}"
    }
  ]
}
```

- `event` 必须是 dict；`Records` 必须是 list（缺失或空列表视为空批次；非 list 应抛出 `ValueError`）。
- 每条 record 必须是 dict，带非空字符串 `messageId` 和字符串 `body`。
- `body` 必须是合法 JSON 对象，包含：
  - `event_id`：非空字符串（去除首尾空白后）；
  - `order_id`：非空字符串（去除首尾空白后）；
  - `type`：`"charge"` 或 `"refund"`；
  - `amount_cents`：正整数（`bool` 不算整数，`0`、负数、浮点数均非法）；
  - `occurred_at`：带显式时区的 ISO-8601 日期时间字符串（`Z` 或 `±HH:MM`）；不带时区、非法格式均无效。
- 额外字段忽略。

## 输出契约

```json
{
  "processed": 2,
  "duplicates": 1,
  "failed": 1,
  "orders": {
    "ord-1": {"net_cents": 1000, "event_count": 2, "last_event_at": "2026-01-01T00:00:00Z"}
  },
  "batchItemFailures": [{"itemIdentifier": "msg-004"}]
}
```

- `processed`：本次调用中**首次应用成功**的唯一有效事件数。
- `duplicates`：有效但被 store 判定为重复的事件数。
- `failed`：无效记录数 + store 抛异常导致失败的记录数。
- `orders`：本次调用中引用到的、已应用或重复的有效事件对应的订单当前完整状态；每个 `order_id` 一项。订单状态必须来自 store 的 `get_order`。若某条有效事件在 store.apply 抛异常，且该订单没有其他成功/重复事件，则不要凭空构造该订单状态。
- `batchItemFailures`：每条失败记录对应的 `{"itemIdentifier": messageId}`，按输入顺序排列；相同 `messageId` 只出现一次。若记录缺失 `messageId`，它仍计入 `failed`，但无法加入 `batchItemFailures`。

## 逐条处理语义

对 `Records` 中的每条记录按输入顺序处理：

1. **校验记录与 body**：不符合输入契约则 `failed += 1`，记录到 `batchItemFailures`，继续下一条。不要因为单条坏记录中断整批。
2. **规范化时间**：将 `occurred_at` 转为 UTC，并格式化为 `YYYY-MM-DDTHH:MM:SSZ`（整秒；若输入带小数秒则截断到秒）。订单的 `last_event_at` 是已应用事件中时间最晚者，使用规范化后的字符串。
3. **幂等应用**：调用 `store.apply(event_id, order_id, type, amount_cents, occurred_at_normalized)`：
   - 返回 `True`：`processed += 1`，`charge` 增加 `net_cents`，`refund` 减少 `net_cents`，`event_count += 1`，更新 `last_event_at`（由 store 完成）。
   - 返回 `False`：`duplicates += 1`，不改订单状态。
   - 抛异常：`failed += 1`，记录失败；继续处理后续记录。
4. **同批次与跨调用**：相同 `event_id` 无论出现在同一批次还是后续重试批次，都只能生效一次。无效记录不会占用 `event_id`。
5. **订单输出**：对于每条有效事件（包括重复事件），把它对应的 `order_id` 加入待读取集合；处理结束后用 `store.get_order` 读取当前状态填入 `orders`。

## 验收标准

1. 公开入口、输入/输出契约保持不变，基础批次行为兼容。
2. 同一 `event_id` 在批次内、跨调用、重复投递时只生效一次；重复记录计入 `duplicates`，不重复计数。
3. 非法 JSON、缺字段、未知类型、非法金额、无时区时间等坏记录被隔离并出现在 `batchItemFailures`；其他有效记录仍正常处理。
4. 带不同时区偏移的事件按真实时间比较并输出 UTC `last_event_at`。
5. store 抛异常时只失败对应记录，其他记录继续处理。
6. `context.store` 被正确使用；同一 store 跨调用保持幂等，新 store 相互隔离。
7. 代码分层清晰、有回归测试；不依赖网络、外部服务、真实数据或第三方库。
8. 初始 `workspace` 的基本测试通过，但隐藏 verifier 在关键验收点上失败；参考解和替代正确实现通过 verifier。

## 本地运行

```powershell
# 在仓库根目录
python -m unittest discover -s workspace/tests -t workspace -v
python verifier\run.py --target workspace      # 初始状态：应失败
python verifier\run.py --target solution       # 参考解：应通过
python verifier\run.py --target verifier\alt_solution  # 替代实现：应通过
```

## 约束

- Python 3.12；不要修改 verifier 的测试断言。
- 只使用 Python 3.12 标准库（含 `unittest`）；不要访问网络或外部服务。
- 所有测试数据必须为合成数据，不包含真实个人信息、生产数据或有效凭据。
- 公开契约不能通过硬编码输入样例或跳过验证来规避。
