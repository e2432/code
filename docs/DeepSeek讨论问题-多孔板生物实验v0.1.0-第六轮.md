# DeepSeek 第六轮核对问题：多孔板统计和预算

1. 1000 calibration seed 中 B 的参数估计是否足够支撑 99% 分位？请给出残差模型检查通过后的保守性证明或增加 calibration 样本量。
2. 62 基线、12 计划重试、8 余量的动作账本如何与 `plate_read`、失败请求、`retry_of` 和吸头消耗逐项关联？
3. 第 83 个请求和第三次读板均 `counted=false` 时，verifier 如何区分科学事件、请求拒绝事件和预算使用量？
