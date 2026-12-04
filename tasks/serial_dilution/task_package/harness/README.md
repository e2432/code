# serial-dilution-pipetting 集成说明

在可访问 Docker 的 Linux 主机中，从包含本次 ZIP 的仓库根目录运行下列命令。运行前激活安装了 Harbor 0.25.0 的 Python 环境。保留输出中的 Evidence 路径，以便核对本局服务快照、试次异常和独立评分。

```bash
export AFE_RUN_ROOT="$(mktemp -d "$HOME/afe-run-XXXXXX")"
bash validation/native_harbor.sh prepare
bash validation/native_harbor.sh reference serial-dilution-pipetting
```

本包通过 Unix socket 访问仪器。正式参考试次含随机移液误差，核对 reward 与科学得分的一致性，并检查逐管记录。


已准备好仪器服务和 /work 时，可由评审运行 `solution/solve.sh`。该入口使用任务公开客户端。
