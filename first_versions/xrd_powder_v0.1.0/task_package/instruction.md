# 粉末制样与 XRD 任务

版本 v0.1.2-alpha，AFE L1。Agent 对合成粉末完成称量、研磨、筛分、装样、校平、锁定和一次 XRD 扫描，并在有限参考谱库中提交物相判断。任务不承担真实未知材料鉴定或定量相分析。

动作顺序为 `observe`、`weigh`、`grind`、`sieve`、`load_holder`、`level`、`inspect_mount`、`lock_holder`、`scan`、`finish`。服务端按顺序执行前置条件和 scan、grind、tip、总动作预算。`scan` 返回规范化强度序列、`scan_id` 和谱图哈希，不直接返回峰表。公开协议包含当前有限库的候选峰位，样品真值和 `expected_outcome` 仍由评分器私有保存。三诊断峰、峰位容差、背景、R_wp 和 margin 阈值均待 E1–E3 冻结。Compose、隔离、Harbor 和回放尚未完成。

公开扫描网格从 10° 至 70°（含端点），步长 0.02°，共 3001 个强度值。本 alpha 用局部最大值且归一化强度至少 0.3 作为合成峰提取规则。至少三个分别匹配的峰须同时得到服务谱图和参考峰位支持。强度 0.3 仍待校准。
