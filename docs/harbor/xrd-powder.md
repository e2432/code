# 粉末制样与 XRD的原生 Harbor 验证

发行物 [v0.1.5-alpha](../../dist/afe-xrd-powder-v0.1.5-alpha.zip)。参考程序完成制样、锁定与一次扫描，从 3001 点强度序列提峰并判相。

1. 在目标 Linux 服务器按[公共准备和 Docker 权限排障](../native-harbor.md)克隆仓库、激活环境并运行 `prepare`。如果 `docker info` 报 socket 权限错误，使用该机已授权的 endpoint；采用 docker 组授权后须重新登录。
2. 在同一终端的仓库根目录运行以下命令，记下打印的 `Evidence` 路径。

```bash
bash validation/native_harbor.sh reference xrd-powder
```

3. 在本局 `jobs/trial/<试次>/` 下核对 `result.json`、`artifacts/xrd_snapshot/verifier_session.json`、`verifier/afe_result.json` 和 `verifier/reward.json`。服务名为 `xrd`。默认样例须为 `evaluated / 100 / 1`，本局应有 10 个参考动作和一份成功扫描。

检查 xrd 健康状态及 `XRD_URL`。若 `diagnostic_peaks` 失分，核对同一组三个峰是否同时得到提交峰、实测谱峰和参考峰的支持，最大组内差为 0.15°。

若 Docker 明确报告 `expose` 冲突，或确认 `main` 与 `xrd` 共用 Harbor egress sidecar 网络命名空间且无法解析服务名，可用以下命令重试。保留两次试次目录，回传时标注覆盖配置。

```bash
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference xrd-powder
```
