# 连续稀释与定量移液的原生 Harbor 验证

发行物 [v0.5.10](../../dist/afe-serial-dilution-pipetting-v0.5.10-submission.zip)。参考程序通过 `/run/dilution/action.sock` 完成四级稀释，根据返回的实际转移体积和测量值写报告。

1. 在目标 Linux 服务器按[公共准备和 Docker 权限排障](../native-harbor.md)克隆仓库、激活环境并运行 `prepare`。如果 `docker info` 报 socket 权限错误，使用该机已授权的 endpoint；采用 docker 组授权后须重新登录。
2. 在同一终端的仓库根目录运行以下命令，记下打印的 `Evidence` 路径。

```bash
bash validation/native_harbor.sh reference serial-dilution-pipetting
```

3. 在本局 `jobs/trial/<试次>/` 下核对 `result.json`、`artifacts/run/afe-verifier/export.json`、`verifier/afe_result.json` 和 `verifier/reward.json`。服务名为 `dilution`。完整试次须生成本局快照、`evaluated` 和一致的 reward。科学满分为 `100 / 1`。正式服务使用随机移液误差，低于 100 分时查看 `raw.penalties` 与逐管记录。sn02 使用固定种子 42，经真实 Unix socket 完成 37 个动作，得到 100 分。

核对 `AFE_INSTANCE_ID=default`，服务和 verifier 的 `AFE_RUN_ID` 必须相同。若反馈工具读到空响应，先看 dilution 服务日志。出现 `No module named mujoco` 时，检查是否已按 `tests/Dockerfile` 构建并安装 `mujoco==3.3.0`。

本包通过共享卷内的 Unix socket 通信。检查 `dilution` 服务是否生成了 socket，以及 `export_state.py` 是否完成本局私有快照导出。
