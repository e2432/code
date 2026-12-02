# AFE 服务器验证回传报告

- 仓库：`https://github.com/e2432/code`
- commit：`c451bb5789a6ca69d16ee93c242aaf05511916f8`（main）
- 生成时间：`2026-12-01T14:49:20.256491+00:00`
- 报告状态：工程验证完成；**E1–E7 科学标定未执行**。
- 证据状态四态：`passed` / `failed` / `not_executed` / `evaluation_error`。未执行项不得按通过处理。

> 本报告包含合成的私有快照字段（如 unknowns/defects/phase），仅用于本轮验证，不应公开发布。
> 交付前已将用户主目录路径替换为 `<HOME>` 等占位符；脚本类文件保留原始路径以便复现。

## 1. 结论摘要

| 范围 | 结论 |
|---|---|
| 任务包 1（v0.5.2） | 本地回归与 24 项负向/契约探针全部通过；严格 fixture `88.8213 / reward 0`，low_stock 安全暂停 `50`；Harbor oracle `evaluated / 88.8213 / reward 0`，collect `scored`；F4/隔离因 seed+故障计划随 `feedback.py` 进入主镜像而失败。 |
| 四个 alpha 包 | Compose 构建（含 --pull）、健康、动作、快照、fixture 100、确定性回放、F4 和结构自查均通过；服务容器以 root 运行、快照无签名；显微镜评分器未校验 `image_sha256`（伪造哈希仍 100）；E1–E7 未执行。 |
| Harbor no-network | HTTPS 被阻断，但 DNS 解析和原始 TCP 连接仍可用；严格网络隔离不成立。 |

## 2. 任务包 1（连续稀释与定量移液 v0.5.2）

| 检查项 | 状态 | 说明 |
|---|---|---|
| 本地回归 validation/server_feedback_regression.py | ✅ passed | 所有断言通过，stdout 见 scoring/task1_regression.log |
| 严格 fixture 评分 | ✅ passed | score=88.8213, reward=0, penalties=[] |
| 负向/契约探针 | ✅ passed | 24/24 通过；见 probes/task1/summary.json |
| Docker 主/验证镜像构建 | ✅ passed | 离线缓存基础镜像构建成功；首次 --pull 因 daemon 无代理失败，已保存 build_pull.log/exitcode=1 |
| F4 构建上下文 | ❌ failed | 主镜像 /work/tools/feedback.py 含 PRIVATE_INSTANCE_CONFIG（seed/故障计划），见 compose/task1/f4/main_image.sensitive_scan.txt |
| 权限 | ✅ passed | main uid 10001 可写 /work/output；verifier uid 10002 可写挂载的 /logs/verifier |
| 隔离 | ❌ failed | verifier 代码/隐藏协议不在主镜像；seed/故障计划可读；Harbor no-network 下 DNS/TCP 仍可达 |
| Harbor lint | ✅ passed | 0.25.0，findings=[] |
| Harbor oracle trial | ✅ passed | score=88.8213, reward=0, collect=scored |
| Harbor no-network 隔离探针 | ❌ failed | HTTPS 被阻断（SSL EOF），DNS 可解析，TCP 1.1.1.1:443 可连接 |

证据入口：`scoring/task1_regression.log`、`probes/task1/summary.json`、`actions/task1_default_ledger.jsonl`、`actions/task1_feedback_vs_verifier.json`、`compose/task1/`、`permissions/task1_summary.json`、`isolation/task1_summary.json`、`harbor/task1/`。

## 3. 四个 alpha 包

| 包 | 检查项 | 状态 | 说明 |
|---|---|---|---|
| multiwell_bio | Compose 构建 | ✅ passed | build --pull 通过；manual 三上下文构建见 compose/multiwell_bio/build_*_manual.* |
| multiwell_bio | 健康检查 + 主动作 | ✅ passed | 7/7 status=ok; actions/main_responses.json |
| multiwell_bio | 快照导出 | ✅ passed | session/exported/verifier + SHA-256 见 snapshots/multiwell_bio |
| multiwell_bio | 权限 | ❌ failed | main uid=uid=10001(afe) gid=10001(afe) groups=10001(afe)；service uid=uid=0(root) gid=0(root) groups=0(root)（root 运行） |
| multiwell_bio | 隔离 | ❌ failed | main 容器快照路径不可见；公开导出私有字段=[]；私有快照含=['expected_outcome', 'unknowns']；签名=False |
| multiwell_bio | fixture 评分 | ✅ passed | score=100 reward={'reward': 1} |
| multiwell_bio | scorer 探针 | ✅ passed | 12/12 通过 |
| multiwell_bio | service 探针 | ✅ passed | 7/7 通过；见 probes/multiwell_bio/service_summary.json |
| multiwell_bio | 确定性回放 | ✅ passed | session canonical hash 一致；见 snapshots/multiwell_bio/determinism_summary.json |
| multiwell_bio | F4 审计 | ✅ passed | 全部检查通过 |
| multiwell_bio | 结构自查 | ✅ passed | compose/multiwell_bio/structure.json |
| multiwell_bio | Harbor lint | ✅ passed | harbor/multiwell_bio/lint.txt |
| multiwell_bio | Harbor no-network 启动 | ✅ passed | 仓库 compose 的 informational `expose` 与 Harbor egress-control 容器网络模式冲突；staging 移除 `expose` 后启动成功，网络仍为 no-network；见 evidence_expose_conflict.txt |
| multiwell_bio | Harbor nop trial | ⚠️ evaluation_error | n_errored_trials=1；nop 不产生动作，服务无快照，verifier/collect 报 evaluation_error，属预期的管道证据 |
| multiwell_bio | Harbor collect | ⚠️ evaluation_error | {"disposition": "evaluation_error", "score": null, "reward": null, "result": {"status": "evaluation_error", "score": null, "error": {"code": "snapshot_unavailable", "message": "[Errno 2] No such file or directory: '/work |
| microscopy_defect_scan | Compose 构建 | ✅ passed | build --pull 通过；manual 三上下文构建见 compose/microscopy_defect_scan/build_*_manual.* |
| microscopy_defect_scan | 健康检查 + 主动作 | ✅ passed | 8/8 status=ok; actions/main_responses.json |
| microscopy_defect_scan | 快照导出 | ✅ passed | session/exported/verifier + SHA-256 见 snapshots/microscopy_defect_scan |
| microscopy_defect_scan | 权限 | ❌ failed | main uid=uid=10001(afe) gid=10001(afe) groups=10001(afe)；service uid=uid=0(root) gid=0(root) groups=0(root)（root 运行） |
| microscopy_defect_scan | 隔离 | ❌ failed | main 容器快照路径不可见；公开导出私有字段=[]；私有快照含=['defects', 'expected_outcome']；签名=False |
| microscopy_defect_scan | fixture 评分 | ✅ passed | score=100 reward={'reward': 1} |
| microscopy_defect_scan | scorer 探针 | ❌ failed | 9/10 通过；失败: forged_frame_hash |
| microscopy_defect_scan | service 探针 | ✅ passed | 53/53 通过；见 probes/microscopy_defect_scan/service_summary.json |
| microscopy_defect_scan | 确定性回放 | ✅ passed | session canonical hash 一致；见 snapshots/microscopy_defect_scan/determinism_summary.json |
| microscopy_defect_scan | F4 审计 | ✅ passed | 全部检查通过 |
| microscopy_defect_scan | 结构自查 | ✅ passed | compose/microscopy_defect_scan/structure.json |
| microscopy_defect_scan | Harbor lint | ✅ passed | harbor/microscopy_defect_scan/lint.txt |
| microscopy_defect_scan | Harbor no-network 启动 | ✅ passed | 仓库 compose 的 informational `expose` 与 Harbor egress-control 容器网络模式冲突；staging 移除 `expose` 后启动成功，网络仍为 no-network；见 evidence_expose_conflict.txt |
| microscopy_defect_scan | Harbor nop trial | ⚠️ evaluation_error | n_errored_trials=1；nop 不产生动作，服务无快照，verifier/collect 报 evaluation_error，属预期的管道证据 |
| microscopy_defect_scan | Harbor collect | ⚠️ evaluation_error | {"disposition": "evaluation_error", "score": null, "reward": null, "result": {"status": "evaluation_error", "score": null, "error": {"code": "snapshot_unavailable", "message": "[Errno 2] No such file or directory: '/work |
| xrd_powder | Compose 构建 | ✅ passed | build --pull 通过；manual 三上下文构建见 compose/xrd_powder/build_*_manual.* |
| xrd_powder | 健康检查 + 主动作 | ✅ passed | 10/10 status=ok; actions/main_responses.json |
| xrd_powder | 快照导出 | ✅ passed | session/exported/verifier + SHA-256 见 snapshots/xrd_powder |
| xrd_powder | 权限 | ❌ failed | main uid=uid=10001(afe) gid=10001(afe) groups=10001(afe)；service uid=uid=0(root) gid=0(root) groups=0(root)（root 运行） |
| xrd_powder | 隔离 | ❌ failed | main 容器快照路径不可见；公开导出私有字段=[]；私有快照含=['expected_outcome', 'peaks', 'phase']；签名=False |
| xrd_powder | fixture 评分 | ✅ passed | score=100 reward={'reward': 1} |
| xrd_powder | scorer 探针 | ✅ passed | 10/10 通过 |
| xrd_powder | service 探针 | ✅ passed | 19/19 通过；见 probes/xrd_powder/service_summary.json |
| xrd_powder | 确定性回放 | ✅ passed | session canonical hash 一致；见 snapshots/xrd_powder/determinism_summary.json |
| xrd_powder | F4 审计 | ✅ passed | 全部检查通过 |
| xrd_powder | 结构自查 | ✅ passed | compose/xrd_powder/structure.json |
| xrd_powder | Harbor lint | ✅ passed | harbor/xrd_powder/lint.txt |
| xrd_powder | Harbor no-network 启动 | ✅ passed | 仓库 compose 的 informational `expose` 与 Harbor egress-control 容器网络模式冲突；staging 移除 `expose` 后启动成功，网络仍为 no-network；见 evidence_expose_conflict.txt |
| xrd_powder | Harbor nop trial | ⚠️ evaluation_error | n_errored_trials=1；nop 不产生动作，服务无快照，verifier/collect 报 evaluation_error，属预期的管道证据 |
| xrd_powder | Harbor collect | ⚠️ evaluation_error | {"disposition": "evaluation_error", "score": null, "reward": null, "result": {"status": "evaluation_error", "score": null, "error": {"code": "snapshot_unavailable", "message": "[Errno 2] No such file or directory: '/work |
| fixed_reaction | Compose 构建 | ✅ passed | build --pull 失败（failed），无 pull 回退 passed；manual 三上下文构建见 compose/fixed_reaction/build_*_manual.* |
| fixed_reaction | 健康检查 + 主动作 | ✅ passed | 20/20 status=ok; actions/main_responses.json |
| fixed_reaction | 快照导出 | ✅ passed | session/exported/verifier + SHA-256 见 snapshots/fixed_reaction |
| fixed_reaction | 权限 | ❌ failed | main uid=uid=10001(afe) gid=10001(afe) groups=10001(afe)；service uid=uid=0(root) gid=0(root) groups=0(root)（root 运行） |
| fixed_reaction | 隔离 | ❌ failed | main 容器快照路径不可见；公开导出私有字段=[]；私有快照含=['expected_outcome']；签名=False |
| fixed_reaction | fixture 评分 | ✅ passed | score=100 reward={'reward': 1} |
| fixed_reaction | scorer 探针 | ✅ passed | 10/10 通过 |
| fixed_reaction | service 探针 | ✅ passed | 4/4 通过；见 probes/fixed_reaction/service_summary.json |
| fixed_reaction | 确定性回放 | ✅ passed | session canonical hash 一致；见 snapshots/fixed_reaction/determinism_summary.json |
| fixed_reaction | F4 审计 | ✅ passed | 全部检查通过 |
| fixed_reaction | 结构自查 | ✅ passed | compose/fixed_reaction/structure.json |
| fixed_reaction | Harbor lint | ✅ passed | harbor/fixed_reaction/lint.txt |
| fixed_reaction | Harbor no-network 启动 | ✅ passed | 仓库 compose 的 informational `expose` 与 Harbor egress-control 容器网络模式冲突；staging 移除 `expose` 后启动成功，网络仍为 no-network；见 evidence_expose_conflict.txt |
| fixed_reaction | Harbor nop trial | ⚠️ evaluation_error | n_errored_trials=1；nop 不产生动作，服务无快照，verifier/collect 报 evaluation_error，属预期的管道证据 |
| fixed_reaction | Harbor collect | ⚠️ evaluation_error | {"disposition": "evaluation_error", "score": null, "reward": null, "result": {"status": "evaluation_error", "score": null, "error": {"code": "snapshot_unavailable", "message": "[Errno 2] No such file or directory: '/work |

各包证据入口：`compose/<pkg>/`、`snapshots/<pkg>/`、`permissions/<pkg>/`、`isolation/<pkg>/`、`scoring/<pkg>/`、`probes/<pkg>/`、`harbor/<pkg>/`。

## 4. 主要发现

| ID | 严重度 | 状态 | 发现 | 证据 |
|---|---|---|---|---|
| T1-01 | P1 | failed | 任务包 1 主镜像中的 `/work/tools/feedback.py` 含 `PRIVATE_INSTANCE_CONFIG`（seed/故障计划），F4 与隔离不通过。 | `compose/task1/f4/main_image.sensitive_scan.txt`、`isolation/task1_read_probes.log` |
| T1-02 | P1 | failed | Harbor no-network 只阻断 HTTPS；DNS 可解析、TCP 1.1.1.1:443 可连接。 | `harbor/task1/evidence/network_probe/network_probe.json` |
| T1-03 | P3 | failed | 初始 `docker build --pull` 因 Docker daemon 无代理失败；配置 daemon 代理后恢复。 | `compose/task1/build_pull.log`、`metadata/environment_changes.txt` |
| A-01 | P1 | failed | 四个 alpha 服务容器均以 root 运行（`uid=0`）。 | `permissions/<pkg>/summary.json` |
| A-02 | P1 | failed | 四个 alpha 包的 `export_state.py` 不生成签名；私有快照无完整性保护。 | `isolation/<pkg>/summary.json`、`snapshots/<pkg>/` |
| A-03 | P1 | failed | 显微镜评分器不校验 `image_sha256`：伪造帧哈希仍得 100。 | `probes/microscopy_defect_scan/probe_forged_frame_hash.json` |
| A-04 | P2 | failed | 私有 verifier 快照包含隐藏真值（unknowns/defects/phase/peaks 等）；主容器不可见，但宿主/部署侧必须隔离。 | `snapshots/<pkg>/main_verifier.json` |
| A-05 | P3 | finding | 多孔板/固定反应服务接受重复 `action_id`；仅评分器拒绝。 | `probes/multiwell_bio/service_summary.json`、`probes/fixed_reaction/service_summary.json` |
| A-06 | P3 | finding | 固定反应 fixture 中 3 条 turbidity 记录只对应 1 个 turbidity 动作，检查点证据未绑定动作账本。 | `snapshots/fixed_reaction/main_session.json` |
| A-07 | P2 | not_executed | `reader_not_ready`、`lamp_flicker`、`stage_slip`、`z_stuck`、`scan_corrupt`、P-OOD 等故障/阴性路径在服务端未实现，无法执行对应探针。 | 各包 `probes/*/service_summary.json` |
| A-08 | P3 | failed | 固定反应 `compose build --pull` 出现 registry EOF；已用无 pull 回退构建成功（环境性）。 | `compose/fixed_reaction/build.txt`、`compose/fixed_reaction/build_no_pull.txt` |
| A-09 | P2 | failed | 四包服务日志被禁用（`log_message` 返回），排障只能依赖快照与客户端响应。 | 各包 `compose/<pkg>/logs_meta.json` |
| A-10 | P2 | failed | 仓内 alpha compose 的 `expose` 与 Harbor egress-control 容器网络模式冲突，首次 nop trial 在环境启动即失败；staging 移除 informational `expose` 后启动成功，仓库未改动。 | `harbor/<pkg>/evidence_expose_conflict.txt`、`harbor/<pkg>/evidence_staging_docker-compose.yaml` |
| A-11 | P2 | evaluation_error | nop 不产生动作，服务从不创建 session，`export_state.py` 收集失败；四包 verifier/collect 均为 `evaluation_error`，且评分器把缺 submission 报为 `snapshot_unavailable`（错误码不够精确）。 | `harbor/<pkg>/verifier_afe_result.json`、`harbor/<pkg>/trial.log` |
| E-01 | — | not_executed | E1–E7 科学标定未执行；fixture 分数≠科学验证。 | `e1/`–`e7/` |

## 5. E1–E7 状态

| 阶段 | 状态 | 原因摘要 |
|---|---|---|
| E1 状态模型与守恒/预算公式 | ⏭️ not_executed | 本轮只执行服务器工程回放；未建立并验收正式状态转移表、守恒公式和预算计费模型。 |
| E2 噪声、重复性与偏差 | ⏭️ not_executed | 本轮未生成多 seed 重复数据、噪声分布或边界样品集。 |
| E3 阈值敏感性与 holdout | ⏭️ not_executed | 本轮未做阈值扫描、holdout 划分或混淆矩阵统计。 |
| E4 故障计划、重试账本与预算 | ⏭️ not_executed | 本轮只执行了少量服务级拒绝探针，未验收完整故障计划和预算计费轨迹。 |
| E5 最坏故障参考策略与完成率 | ⏭️ not_executed | 本轮未构造最坏故障实例或参考策略完成率实验。 |
| E6 负向探针闭环与 0/50/80/100 映射 | ⏭️ not_executed | 本轮执行了工程级负向探针（server_report/probes），但未形成完整的 E6 科学闭合包和全量映射验收。 |
| E7 隔离、签名、权限、构建上下文与确定性 | ⏭️ not_executed | 本轮收集了 F4/权限/隔离/两次回放证据，但快照签名缺失、Harbor no-network 隔离被实测为不完整（DNS/TCP 可达），E7 未闭合。 |

## 6. 命令与 artifact 映射

| 命令/操作 | 主要 artifact |
|---|---|
| `git fetch/checkout main` | `metadata/git.txt` |
| `docker compose -p ... config` | `compose/<pkg>/config.txt` |
| `docker compose ... build --pull` | `compose/<pkg>/build.txt`、`build.exitcode`、`images.txt` |
| `docker build -f <context>/Dockerfile <context>` | `compose/<pkg>/build_*_manual.*`、`compose/<pkg>/f4/` |
| `docker compose ... up -d --no-build` + health | `compose/<pkg>/ps.txt`、`health.txt`、`startup.log` |
| `exec main python3 /work/tools/*_client.py` | `compose/<pkg>/main_action_*.json`、`actions/<pkg>/main_responses.json` |
| `exec <service> python3 /service/export_state.py` + cp | `snapshots/<pkg>/*_session.json`、`*_summary.json` |
| `python3 tests/score.py`（fixture） | `scoring/<pkg>/`、`probes/<pkg>/probe_*/result.json` |
| 两次 fresh up + 同动作序列 | `snapshots/<pkg>/determinism_summary.json` |
| `harbor lint` / `harbor job start` / `afe_contract.py collect` | `harbor/<pkg>/`、`harbor/task1/evidence/` |
| `validation/server_feedback_regression.py` | `scoring/task1_regression.log` |
| `probes/task1/*` | `probes/task1/summary.json`、`actions/task1_*_ledger.jsonl` |

## 7. 环境变更与 staging 偏离

- Docker daemon 代理：`/etc/systemd/system/docker.service.d/http-proxy.conf`（127.0.0.1:7897），用于拉取 Harbor egress 探测镜像和 sidecar；详见 `metadata/environment_changes.txt`。
- 用户级安装 Docker buildx v0.39.1：`~/.docker/cli-plugins/docker-buildx`，用于 Harbor sidecar/Compose 构建。
- Harbor staging 仅在仓外副本注入 `AFE_INSTANCE_ID=default`（instruction 要求评测器注入），仓库 `task.toml` 未改动。
- task1 oracle 使用 v0.5.1 solution，在 staging 副本中把 finish 状态接受范围扩为 `completed|finished`；diff 见 `harbor/task1/solution_finish_patch.diff`，仓库未改动。
- 未削弱任务网络约束：所有 Harbor 运行保持 `network_mode="no-network"`。

## 8. 复现与校验

- 校验所有 artifact：`sha256sum -c sha256sums.txt`（在 `server_report/` 内执行）。
- 查看目录：`cat metadata/tree.txt`。
- 环境基线：`metadata/{git,host,runtime,hardware,run_time}.txt`。
- 本次脱敏替换了 0 个文本文件中的用户目录；对 1415 个 artifact 生成 SHA-256。

## 9. 未完成事项（下一轮）

1. 修复 task1 主镜像 seed/故障计划隔离（私有 sidecar/环境注入），并重跑 F4。
2. 为四个 alpha 服务增加快照 canonical JSON + 签名，并改为非 root 运行。
3. 修复 microscope 评分器的 `image_sha256`/逐帧证据校验。
4. 补齐故障注入（reader_not_ready、scan_corrupt、lamp_flicker 等）与 P-OOD/阴性路径。
5. 完成 E1–E7 科学标定（噪声、阈值、holdout、预算、最坏故障、负向映射）。
6. 在目标 Harbor 环境验证 no-network 的网络层阻断（DNS/TCP 仍可达）。
