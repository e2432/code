# v0.5.1 / v0.5.2 Ubuntu 验证说明

本文用于在 Linux/Ubuntu 主机上复核第一个任务包。v0.5.1 的历史证据保存在 `validation/afe-v051-test/`，当前代码为 v0.5.2。命令只使用任务包随附的 Python 工具和官方 AFE 自查工具。Docker 构建可以在普通 Ubuntu 主机执行，Harbor 运行和 Harbor lint 需要目标平台本身提供对应入口。

## 1. 下载工程

```bash
sudo apt-get update
sudo apt-get install -y git python3 python3-venv python3-pip ca-certificates
git clone https://github.com/e243/code.git
cd code
```

如果仓库为私有仓库，`git clone` 会要求 GitHub 凭据。不要把访问令牌写进命令、脚本或提交文件。

## 2. 建立 Python 环境

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

官方工具在 Python 3.11 及以上可直接运行。任务包评分器只使用 Python 标准库，不需要额外的 Python 依赖。

## 3. 运行标准 fixture 回归

```bash
set -euxo pipefail
RUN_ROOT="$(mktemp -d)"
mkdir -p "$RUN_ROOT/work/input" "$RUN_ROOT/work/output" "$RUN_ROOT/logs"

cp task_package/environment/input/protocol.json \
  "$RUN_ROOT/work/input/protocol.json"
cp task_package/tests/fixtures/valid_submission.json \
  "$RUN_ROOT/work/output/submission.json"
cp task_package/tests/fixtures/valid_progress.json \
  "$RUN_ROOT/work/output/progress.json"
cp task_package/tests/fixtures/valid_run_state.json \
  "$RUN_ROOT/work/output/run_state.json"
cp task_package/tests/fixtures/events.jsonl \
  "$RUN_ROOT/work/output/events.jsonl"

AFE_WORKDIR="$RUN_ROOT/work" \
AFE_LOG_DIR="$RUN_ROOT/logs" \
AFE_INSTANCE_ID=default \
python3 task_package/tests/score.py

cat "$RUN_ROOT/logs/afe_result.json"
cat "$RUN_ROOT/logs/reward.json"
```

期望结果是 `status=evaluated`、`score=100`、`raw.outcome=completed` 和 `reward=1`。v0.5.2 的评分器从评分镜像内固定协议读取真值，`AFE_INSTANCE_ID` 是正式评测必填项。保留 `RUN_ROOT` 路径，后续契约检查和收集证据会使用它。

## 4. 检查提交格式和 AFE 契约

```bash
python3 task_package/environment/tools/check_submission.py \
  task_package/environment/input/protocol.json \
  task_package/tests/fixtures/valid_submission.json

python3 references/official/afe-task-2.0.0/afe-task/scripts/afe_contract.py \
  result "$RUN_ROOT/logs/afe_result.json"
```

第一条应输出 `basic validation passed for 37 actions`。第二条应输出 `valid=true` 且 `errors=[]`。

## 5. 运行官方结构自查

```bash
python3 references/official/afe-task-2.0.0/afe-task/scripts/check_structure.py \
  task_package \
  --output "$RUN_ROOT/structure.json" \
  --build-context environment/Dockerfile=environment \
  --build-context tests/Dockerfile=tests

cat "$RUN_ROOT/structure.json"
```

Linux 预期会正确识别 Windows 本地被反斜杠影响的两个路径项。应把实际输出原样保存，不要把“预期”改写成“已验证”。

## 6. 在 Ubuntu 本地构建两个 Docker 镜像

先确认 Docker 服务可用：

```bash
docker version
```

然后使用与 Dockerfile 约定一致的构建上下文：

```bash
docker build -f task_package/environment/Dockerfile task_package/environment
docker build -f task_package/tests/Dockerfile task_package/tests
```

这两条命令只能证明 Ubuntu 主机按给定上下文可以构建。它们不等同于 Harbor 的真实构建上下文确认，也不等同于 Harbor lint。

## 7. Harbor 0.25.0 运行后的结果收集

Harbor 的任务启动命令取决于部署方的控制板或封装脚本，仓库不虚构一个通用 CLI。请用平台管理员提供的命令启动 `task_package`，并保留该 trial 的 verifier 日志目录。运行结束后在 Ubuntu 主机执行官方收集器：

```bash
python3 references/official/AFE_task_package_template_v1.0.1/AFE_task_package_template/平台接入/afe_contract.py \
  collect /path/to/trial/verifier \
  --supports-over-target false \
  --output /path/to/trial/collected_result.json

cat /path/to/trial/collected_result.json
```

将 `/path/to/trial/verifier` 替换为实际 trial 目录。`supports-over-target` 必须与 `task.toml` 中的 `metadata.afe.supports_over_target = false` 一致。收集器返回 `disposition=scored` 时才有最终分数。`evaluation_error`、`pending_review` 和 `unmapped_status` 需要保留其原始日志并按状态处理。

## 8. 回填验证记录

把以下四类证据分别写入 `docs/validation_record.md`，并附命令输出或日志路径：

- Ubuntu fixture 回归和 `afe_contract.py` 结果
- 两个 Dockerfile 的真实构建结果及镜像摘要
- Harbor 实际运行结果、verifier 日志和收集器输出
- 目标 Harbor 版本和 F7 lint 的原始输出

没有实际运行的项目保持“未执行”或“预期”，不能用本地 Docker 或 Windows 统计替代 Harbor/Linux 证据。
