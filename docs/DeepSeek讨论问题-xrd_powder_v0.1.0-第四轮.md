# DeepSeek 第四轮未决问题：XRD

1. 请冻结 `scan` 原始谱图、规范化谱图、`scan_id`、`spectrum_sha256` 和公开参考库的字段，确保扫描响应不泄漏相名或峰表。
2. `R_wp`、margin、LOD 和峰分配唯一性的 holdout 通过标准请给出具体数值。样本量 300 不能替代科学门定义。
3. `sample_prep_failed` 作为错误码时，服务快照、Agent 报告和 `unscannable` 结果如何关联？请给出未锁定、欠填、过填和污染的唯一错误码与分数。
