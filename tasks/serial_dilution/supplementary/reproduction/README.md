# serial-dilution-pipetting 的复现记录

wp 使用 Harbor 0.25.0、Docker Engine 29.1.3、Docker Compose 2.40.3 和 Python 3.12.16，对 default 实例执行了 37 个参考动作，得到 evaluated、100 分及 reward 1。原始评分文件和奖励文件附在本目录。被测试的发行提交为 `3fdfe36`，对应 ZIP 的 SHA-256 为 `d81acdac5a57f328c096daf8ea64f3a0071fb7147231aa0a72eaa42de763c6e3`。本次调整了署名、任务描述与补充材料，历史实测对应上述哈希。

在可访问 Docker 的 Linux 主机中，从包含本次 ZIP 的仓库根目录运行下列命令。运行前激活安装了 Harbor 0.25.0 的 Python 环境。保留输出中的 Evidence 路径，以便核对本局服务快照、试次异常和独立评分。

```bash
export AFE_RUN_ROOT="$(mktemp -d "$HOME/afe-run-XXXXXX")"
bash validation/native_harbor.sh prepare
bash validation/native_harbor.sh reference serial-dilution-pipetting
```

本包通过 Unix socket 访问仪器。正式参考试次含随机移液误差，核对 reward 与科学得分的一致性，并检查逐管记录。

[原始试次](https://github.com/e2432/code/tree/2b65d9362a5fc27fe769d5f2f8ccb7106626c9de/validation/native-harbor-wp-2026-12-04/evidence/reference-serial-dilution-pipetting-ym9F11/jobs/trial/task_package__puEmme5) · [环境、安装与已知问题](https://github.com/e2432/code/tree/2b65d9362a5fc27fe769d5f2f8ccb7106626c9de/validation/native-harbor-wp-2026-12-04)
