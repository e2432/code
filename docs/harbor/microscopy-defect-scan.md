# 显微镜导航与缺陷扫描的原生 Harbor 验证

发行物 [v0.1.2-alpha](../../dist/afe-microscopy-defect-scan-v0.1.2-alpha.zip)。参考程序先对焦，采集 25 个瓦片的样品帧及两张独立对照帧，再提交定位和逐帧哈希。

1. 在目标 Linux 服务器按[公共准备和 Docker 权限排障](../native-harbor.md)克隆仓库、激活环境并运行 `prepare`。如果 `docker info` 报 socket 权限错误，使用该机已授权的 endpoint；采用 docker 组授权后须重新登录。
2. 在同一终端的仓库根目录运行以下命令，记下打印的 `Evidence` 路径。

```bash
bash validation/native_harbor.sh reference microscopy-defect-scan
```

3. 在本局 `jobs/trial/<试次>/` 下核对 `result.json`、`artifacts/microscope_snapshot/verifier_session.json`、`verifier/afe_result.json` 和 `verifier/reward.json`。服务名为 `microscope`。默认样例须为 `evaluated / 100 / 1`，本局应有 56 个参考动作、27 张图像。

检查 microscope 健康状态及 `MICROSCOPE_URL`。若缺覆盖，查样品帧是否覆盖 T1 到 T25，阳性和阴性校准帧单独计算。

若 Docker 明确报告 `expose` 冲突，或确认 `main` 与 `microscope` 共用 Harbor egress sidecar 网络命名空间且无法解析服务名，可用以下命令重试。保留两次试次目录，回传时标注覆盖配置。

```bash
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference microscopy-defect-scan
```
