# microscopy-defect-scan 集成说明

在可访问 Docker 的 Linux 主机中，从包含本次 ZIP 的仓库根目录运行下列命令。运行前激活安装了 Harbor 0.25.0 的 Python 环境。保留输出中的 Evidence 路径，以便核对本局服务快照、试次异常和独立评分。

```bash
export AFE_RUN_ROOT="$(mktemp -d "$HOME/afe-run-XXXXXX")"
bash validation/native_harbor.sh prepare
export PYTHONPATH="$PWD/tasks/microscopy_defect_scan/task_package/harness${PYTHONPATH:+:$PYTHONPATH}"
AFE_SHARED_SIDECAR=1 bash validation/native_harbor.sh reference microscopy-defect-scan
```

wp 的成功配置使用共享网络命名空间和 YAML 兼容处理。四个确定性 HTTP 包的参考验收目标为 evaluated、100 分、reward 1。


已准备好仪器服务和 /work 时，可由评审运行 `solution/solve.sh`。该入口使用任务公开客户端。
