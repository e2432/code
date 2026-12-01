# 粉末制样与 XRD 任务

版本 v0.1.0-alpha，AFE L1。Agent 对合成粉末完成称量、研磨、筛分、装样、校平、锁定和一次 XRD 扫描，并在有限参考谱库中提交物相判断。任务不承担真实未知材料鉴定或定量相分析。

动作包括 `observe`、`weigh`、`grind`、`sieve`、`load_holder`、`level`、`lock_holder`、`scan`、`finish`。只有锁定后的装样才可扫描。三诊断峰、峰位容差、背景、R_wp 和 margin 阈值均待 E1–E3 冻结。Compose、隔离、Harbor 和回放尚未完成。
