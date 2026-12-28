# 验证原始输出

- 环境：Windows 11 x64（Windows NT 10.0.26300.0），Python 3.12.14，无第三方依赖，离线运行。
- 记录日期：2026-12-28。
- 以下 `.txt` 文件是实际运行命令捕获的原始输出（stdout + stderr）；耗时数字随运行机器变化。`exit_codes.json` 记录命令与退出码。
- 为保护本机隐私，`workspace_verifier.txt` 仅将绝对路径替换为 `<repo>` / `<python>`，其余输出保持原样。

| 文件 | 命令 | 退出码 | 实际结果摘要 |
|---|---|---:|---|
| `workspace_basic.txt` | `python -m unittest discover -s workspace/tests -t workspace -v` | 0 | `Ran 4 tests ... OK` |
| `workspace_verifier.txt` | `python verifier/run.py --target workspace` | 1 | `Ran 13 tests`；`FAILED (failures=5, errors=6)` |
| `solution_verifier.txt` | `python verifier/run.py --target solution` | 0 | `Ran 13 tests ... OK` |
| `alt_verifier.txt` | `python verifier/run.py --target verifier/alt_solution` | 0 | `Ran 13 tests ... OK` |
| `verify_all.txt` | `python scripts/verify_all.py` | 0 | 四项检查全部 PASS |

初始 workspace 的 verifier 失败是基准题初始遗留实现的实际测试结果，用于证明任务有可测量的改进目标；不是运行环境或命令错误。参考解与结构不同的替代实现均通过同一套 13 项外部行为测试。
