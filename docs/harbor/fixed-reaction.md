# 固定配方化学反应的原生 Harbor 验证

发行物 [v0.1.7-alpha](../../dist/afe-fixed-reaction-v0.1.7-alpha.zip)。参考程序按固定配方投料、取样、检查双空白，依次过滤、洗涤、干燥和称量，以实测净质量判断回收结果。

1. 在目标 Linux 服务器按[公共准备和 Docker 权限排障](../native-harbor.md)克隆仓库、激活环境并运行 `prepare`。如果 `docker info` 报 socket 权限错误，使用该机已授权的 endpoint；采用 docker 组授权后须重新登录。
2. 在同一终端的仓库根目录运行以下命令，记下打印的 `Evidence` 路径。

```bash
bash validation/native_harbor.sh reference fixed-reaction
```

3. 在本局 `jobs/trial/<试次>/` 下核对 `result.json`、`artifacts/reaction_snapshot/verifier_session.json`、`verifier/afe_result.json` 和 `verifier/reward.json`。服务名为 `reaction`。默认样例须为 `evaluated / 100 / 1`，本局应有 23 个参考动作。

检查 reaction 健康状态及 `REACTION_URL`。若产率不符，核对两种各 50 mL 的投料、空滤膜皮重、末两次毛重和 1.001 g 的理论产量。

若 Docker 明确报告 `expose` 冲突，或确认 `main` 与 `reaction` 共用 Harbor egress sidecar 网络命名空间且无法解析服务名，可用以下命令重试。保留两次试次目录，回传时标注覆盖配置。

```bash
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference fixed-reaction
```
