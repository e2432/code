# DeepSeek 第六轮核对问题：XRD pending_review 管线

1. `pending_calibration` 时 `afe_result.status=pending_review`、`score=null` 和不写 reward 是否适用于四个 XRD 验证入口？请给出 contract 检查和回放 fixture。
2. 参考库公开、P-OOD 隐藏、谱图返回和 verifier 重算如何在镜像层与服务快照中分隔？
3. `R_wp`、margin、LOD 和峰位窗冻结后，如何升级同一 fixture 从 `pending_review` 到 `evaluated`，并保持协议哈希可追溯？
