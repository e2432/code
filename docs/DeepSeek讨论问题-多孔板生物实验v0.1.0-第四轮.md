# DeepSeek 第四轮未决问题：多孔板

1. `B` 若由 99% 分位估计，100 个 calibration seed 尾部样本不足。请选择更大 calibration 集合、参数化误差模型或保守独立上界，并给出唯一冻结规则。
2. 74 个动作中，失败动作、`retry_of`、`pick_tip` 和服务拒绝是否都计入 `max_actions`？请给出动作账本字段和重试换头规则，使 82 可复算。
3. 35 孔的 Read 1/Read 2 覆盖、标准曲线、QC、blank 和 boundary 的观测如何进入同一评分器？请给出第二次读板失败、部分读板和空白失败的唯一分数。
