# 粉末制样与 XRD v0.1.0-alpha：Ubuntu 服务器验证教程

版本：2026-12-01
证据级别：L1 / alpha / pending_calibration

## 1. 平台和边界

本包在 Ubuntu 的 Docker Compose 合成 XRD 服务中验证。主容器 main 调用 xrd:8000，服务维护制样顺序、锁定状态、扫描预算和合成谱图。它不是实物 XRD 仪器，也不是真实粉体、样品台或衍射物理仿真。当前谱图是确定性合成数组，公开协议给出有限候选峰位，私有物相和峰表仍在服务侧。E1–E7 完成前，不能宣称 P-CN/方解石混淆、R_wp、LOD、库外阴性或 5 次扫描预算已经验证。

## 2. 准备服务器

~~~bash
sudo apt-get update
sudo apt-get install -y git python3 python3-venv ca-certificates jq
git clone https://github.com/e2432/code.git afe-code
cd afe-code
python3 --version
docker version
docker compose version
git rev-parse HEAD | tee /tmp/afe-commit.txt
mkdir -p server_runs/xrd_powder_v0.1.0
~~~

## 3. 服务和构建上下文

~~~text
first_versions/xrd_powder_v0.1.0/task_package/
├── environment/Dockerfile              # main，context=environment/
├── environment/xrd_service/Dockerfile  # xrd，context=environment/xrd_service/
├── environment/docker-compose.yaml
└── tests/Dockerfile                    # verifier，context=tests/
~~~

Compose 项目名为 afe-xrd，服务名为 main、xrd，卷名为 afe-xrd_xrd_snapshot。服务无宿主端口。

## 4. 构建、F4、镜像绑定和启动

~~~bash
cd first_versions/xrd_powder_v0.1.0/task_package
set -euo pipefail
export REPO_ROOT="$(git rev-parse --show-toplevel)"
export AFE_PROJECT=afe-xrd-$(date +%Y%m%d%H%M%S)
export AFE_BUILD_ID="$(git rev-parse --short HEAD)-$(date +%Y%m%d%H%M%S)"
export RUN_DIR="$REPO_ROOT/server_runs/xrd_powder_v0.1.0/$AFE_BUILD_ID"
mkdir -p "$RUN_DIR"
docker compose -p "$AFE_PROJECT" -f environment/docker-compose.yaml config \
  | tee "$RUN_DIR/compose.config.yaml"
docker compose -p "$AFE_PROJECT" -f environment/docker-compose.yaml build --pull \
  2>&1 | tee "$RUN_DIR/build.log"
find environment -maxdepth 2 -type f -print | sort > "$RUN_DIR/environment-files.txt"
find tests -maxdepth 2 -type f -print | sort > "$RUN_DIR/tests-files.txt"
docker build --no-cache -f environment/Dockerfile environment \
  2>&1 | tee "$RUN_DIR/main-context-build.log"
docker build --no-cache -f environment/xrd_service/Dockerfile environment/xrd_service \
  2>&1 | tee "$RUN_DIR/xrd-context-build.log"
docker build --no-cache -f tests/Dockerfile tests \
  2>&1 | tee "$RUN_DIR/tests-context-build.log"
docker image inspect "afe-xrd-main:$AFE_BUILD_ID" \
  --format '{{.Id}} {{json .RepoDigests}}' | tee "$RUN_DIR/main-image.txt"
docker image inspect "afe-xrd-xrd:$AFE_BUILD_ID" \
  --format '{{.Id}} {{json .RepoDigests}}' | tee "$RUN_DIR/xrd-image.txt"
docker compose -p "$AFE_PROJECT" -f environment/docker-compose.yaml up -d --no-build
docker compose -p "$AFE_PROJECT" -f environment/docker-compose.yaml ps | tee "$RUN_DIR/compose-ps.txt"
docker compose -p "$AFE_PROJECT" -f environment/docker-compose.yaml ps -q main | xargs docker inspect \
  --format '{{.Image}} {{.Config.User}}' | tee "$RUN_DIR/main-runtime-image.txt"
docker compose -p "$AFE_PROJECT" -f environment/docker-compose.yaml ps -q xrd | xargs docker inspect \
  --format '{{.Image}} {{.Config.User}}' | tee "$RUN_DIR/xrd-runtime-image.txt"
~~~

构建失败即停止。运行容器 Image 必须与本次构建的 ID 相同。

## 5. 制样、锁定、扫描和快照

动作顺序必须按服务合同执行。下面的最小回放只验证一条可达路径。

~~~bash
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml exec xrd \
  python3 -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health').read().decode())" \
  | tee "$RUN_DIR/xrd-health.json"

cat >/tmp/xrd-lock.json <<'JSON'
{"type":"lock_holder","action_id":"xrd-lock-1","step_id":"lock_holder","attempt":1}
JSON
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml cp /tmp/xrd-lock.json main:/work/action.json
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml exec -e AFE_INSTANCE_ID=default main \
  python3 /work/tools/xrd_client.py --action /work/action.json \
  | tee "$RUN_DIR/lock-response.json"

cat >/tmp/xrd-scan.json <<'JSON'
{"type":"scan","action_id":"xrd-scan-1","step_id":"scan_unknown","attempt":1}
JSON
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml cp /tmp/xrd-scan.json main:/work/action.json
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml exec -e AFE_INSTANCE_ID=default main \
  python3 /work/tools/xrd_client.py --action /work/action.json \
  | tee "$RUN_DIR/scan-response.json"

docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml exec xrd python3 /service/export_state.py \
  | tee "$RUN_DIR/export.log"
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml cp xrd:/xrd_snapshot/session.json "$RUN_DIR/session.json"
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml cp xrd:/xrd_snapshot/exported_session.json "$RUN_DIR/exported_session.json"
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml cp xrd:/xrd_snapshot/verifier_session.json "$RUN_DIR/verifier_session.json"
sha256sum "$RUN_DIR"/*.json | tee "$RUN_DIR/snapshot-sha256.txt"
jq 'keys' "$RUN_DIR/exported_session.json"
jq '.phase, .peaks, .expected_outcome' "$RUN_DIR/verifier_session.json"
~~~

当前服务会在 scan 响应中返回合成强度序列和谱图哈希。服务返回峰表或私有字段都应记录为答案泄漏问题。检查 UID 和卷写权限。

~~~bash
main_id=$(docker compose -p "$AFE_PROJECT" -f environment/docker-compose.yaml ps -q main)
docker exec "$main_id" id
docker exec "$main_id" sh -c 'touch /work/output/permission-test && rm /work/output/permission-test'
xrd_id=$(docker compose -p "$AFE_PROJECT" -f environment/docker-compose.yaml ps -q xrd)
docker exec "$xrd_id" id
docker exec "$xrd_id" sh -c 'touch /xrd_snapshot/permission-test && rm /xrd_snapshot/permission-test'
~~~

## 6. fixture 评分和负向探针

~~~bash
mkdir -p "$RUN_DIR/work/output" "$RUN_DIR/verifier_logs"
cp tests/fixtures/valid_submission.json "$RUN_DIR/work/output/submission.json"
cp tests/fixtures/valid_progress.json "$RUN_DIR/work/output/progress.json"
cp tests/fixtures/valid_run_state.json "$RUN_DIR/work/output/run_state.json"
cp tests/fixtures/events.jsonl "$RUN_DIR/work/output/events.jsonl"
cp tests/fixtures/session.json "$RUN_DIR/fixture_session.json"
AFE_WORKDIR="$RUN_DIR/work" AFE_LOG_DIR="$RUN_DIR/verifier_logs" \
  AFE_INSTANCE_ID=default AFE_XRD_SNAPSHOT="$RUN_DIR/fixture_session.json" \
  python3 tests/score.py
cat "$RUN_DIR/verifier_logs/afe_result.json"
cat "$RUN_DIR/verifier_logs/reward.json" 2>/dev/null || true
~~~

| 探针 | 预期 |
|---|---|
| 未锁定扫描 | 服务拒绝或 scan_not_ready，0 |
| 缺制样步骤 | required_action_missing，0 |
| 伪造三峰 | diagnostic_peaks，0 |
| 错误物相 | phase_mismatch，0 |
| 重复扫描/超过预算 | 服务拒绝或 budget_exceeded |
| 伪造 scan ID/谱图哈希 | scan_evidence_missing 或 invalid |
| P-OOD 强行报库内相 | 必须在最终 expected_outcome 合同中失败 |
| 缺实例 pin | evaluation_error、score=null |

当前评分器使用服务快照峰位重算近似三峰，尚未实现最终公开参考强度库、R_wp、margin 和 out-of-library 判据。当前 fixture 分数只代表接口闭环。

这里使用包内成对的 fixture/session.json，保证制样动作账本与评分提交一致。Compose 冒烟生成的 session.json 仍用于服务状态检查，直接拿它评分会因为动作数量不同而触发 invalid_submission。

## 7. Harbor lint、F4 和收集

~~~bash
python3 references/official/AFE_task_package_template_v1.0.1/AFE_task_package_template/自查工具/check_structure.py \
  . --output "$RUN_DIR/structure.json" \
  --build-context environment/Dockerfile=environment \
  --build-context tests/Dockerfile=tests
python3 references/official/AFE_task_package_template_v1.0.1/AFE_task_package_template/平台接入/afe_contract.py \
  collect /path/to/trial/verifier --supports-over-target false \
  --output "$RUN_DIR/collected_result.json"
~~~

保存 Harbor 0.25.0 版本、F7 lint 原始输出、退出码、trial verifier 目录、Compose 配置、三个构建上下文和镜像摘要。仓库没有通用 Harbor CLI，启动命令以目标平台为准。

## 8. E1–E7 科学标定计划

| 阶段 | XRD 数据 | 关闭证据 |
|---|---|---|
| E1 状态模型 | 称量、研磨、筛分、装样、校平、锁定、扫描状态转移 | 动作/schema、失败不改状态、预算表 |
| E2 测量模型 | 峰位零点、仪器展宽、背景、噪声、择优取向、重复扫描 | 单一渲染器参数和重复性报告 |
| E3 判据 | 三诊断峰、峰窗、FWHM、背景、R_wp、margin、LOD、库内/库外 holdout | 阈值表、混淆矩阵和误报/漏报 |
| E4 故障预算 | holder_not_locked、欠填/过填、不平、污染、scan_corrupt、重扫 | 5 次扫描/重试计费轨迹和上界 |
| E5 可完成性 | 参考策略在最坏允许故障下完成制样和扫描 | 100% 参考轨迹通过 |
| E6 负向探针 | 未锁定、欠填、错相、伪峰、重复 scan、P-OOD 强报库内 | 预期状态和 0/50/80/100 映射 |
| E7 工程回放 | 私有峰表隔离、签名快照、UID、镜像 digest、两次谱图哈希 | 签名和确定性回放报告 |

P-CN 与方解石的可分性、峰位容差、R_wp 和负结果在 E2/E3 前只能写成候选合同。有限库必须公开全部 Agent 需要的参考峰位和相对强度，否则任务不可解。

## 9. 清理和报告

~~~bash
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml logs --no-color > "$RUN_DIR/compose.log"
docker compose -p "\$AFE_PROJECT" -f environment/docker-compose.yaml down -v
~~~

报告至少包括 commit、build ID、Compose config、构建日志、镜像/容器 ID、健康检查、动作响应、谱图和快照哈希、公开/私有导出、权限、F4/F7、collect、评分和 E1–E7 状态。
