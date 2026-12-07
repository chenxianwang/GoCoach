# GoCoach 成长曲线数据

[`go-progress.json`](go-progress.json) 是从本地 GoCoach 档案导出的快照。其他项目可按固定的 Git 提交引用这个文件。当前 `schema_version` 为 `1`，比率字段以百分数表示（0–100），未知数值为 `null`。

| JSON 字段 | 曲线与统计口径 |
| --- | --- |
| `game_review.groups` | 野狐复盘按对局时间排序、去重后，每 10 局为一组，保留末尾不足 10 局的一组。每局等权。大错指单手损失至少 6 目。目损曲线沿用 GoCoach 的口径，排除每手平均损失超过 5 目的对局。未评估的对局不进入分母。`game_review` 的整体指标按已评估手数加权。 |
| `rank_history.platforms` | 弈客（`yike`）和野狐（`fox`）分别记录每日最后一个有效段位及截至当天的累计对局数。`rank_value` 用正数表示段、负数表示级。两平台的段位各自定义。 |
| `rank_history.daily` | 两个平台合计的累计对局数，按日期排序。 |
| `tsumego.rolling_accuracy` | 101 围棋本地缓存的正确率。从第 10 题开始计算，窗口最多 40 题。`attempt_number` 从 1 开始，日期使用北京时间。 |

在保有本地档案的电脑上，从仓库根目录执行 `python3 go_review/export_progress.py` 可以重新生成快照。导出重用应用的统计逻辑，只读本地档案。文件内容限于日期、样本数、段位和汇总指标。
