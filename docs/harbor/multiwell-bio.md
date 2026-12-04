# 多孔板生物实验的原生 Harbor 验证

发行物 [v0.1.5-alpha](../../dist/afe-multiwell-bio-v0.1.5-alpha.zip)。参考程序给 15 个未知孔加样，混匀、孵育后取得读板信号，依据标准曲线计算五个样品的浓度与类别。

1. 在目标 Linux 服务器按[公共准备和 Docker 权限排障](../native-harbor.md)克隆仓库、激活环境并运行 `prepare`。如果 `docker info` 报 socket 权限错误，使用该机已授权的 endpoint；采用 docker 组授权后须重新登录。
2. 在同一终端的仓库根目录运行以下命令，记下打印的 `Evidence` 路径。

```bash
bash validation/native_harbor.sh reference multiwell-bio
```

3. 在本局 `jobs/trial/<试次>/` 下核对 `result.json`、`artifacts/reader_snapshot/verifier_session.json`、`verifier/afe_result.json` 和 `verifier/reward.json`。服务名为 `reader`。默认样例须为 `evaluated / 100 / 1`，本局账本应有 22 个参考动作。

检查 reader 健康状态及 `READER_URL`。出现科学失分时，先看读板前的加样孔图及自末次混匀起累计的 600 个合成秒。

若 Docker 明确报告 `expose` 冲突，或确认 `main` 与 `reader` 共用 Harbor egress sidecar 网络命名空间且无法解析服务名，可用以下命令重试。保留两次试次目录，回传时标注覆盖配置。

```bash
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference multiwell-bio
```
