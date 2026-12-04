# 验证记录

## 当前版本 v0.5.10

[随包验证摘要](VALIDATION_SUMMARY.md)列出原有 18 个评分对照与两个公开笔记算法对照、几何边界、隔离、噪声消融和平台状态。v0.5.9 旧笔记对体积误差的定义会使标准样例仅因 quality_record 得 80 分。v0.5.10 明确了如何用成功转移量重建终态体积，修正口径后同一组操作得 100 分。

## v0.5.9 历史记录

归档勘误：最早的 restart 实验复用了评分目录，保留了跨作业评测错误与 first 的 37 动作归档，但覆盖了中断恢复时的评分输出。独立补测原 ZIP 的逐阶段原始文件位于 sn02 的 `~/project/agent/evidence/dilution-059-followup/restart/`。

转移、混匀、测量和校准登记检查工具尖端相对开口、管口及管底的位置。模型的吸头半径为 0.5 mm，杆身半径为 5 mm。默认插入深度 1 mm 是合成几何设定。观察和移动使用独立的三维 2 mm 证据门。在管内的液体操作保留中心偏差作为诊断量。近壁体积损失尚无标定依据。

服务以运行器的 AFE_RUN_ID 标识作业。同一作业中途重启会读取原账本、重放并核对反馈，再接受后续动作。不同作业在同一卷上保留 session.prev.<SHA-256>.json 和 rotated_from。运行器可将同一 AFE_RUN_ID 注入 verifier 校验交接。Compose 默认使用服务容器 hostname 识别同一容器的 restart，重建容器跨机续跑时应显式传入原作业 ID。

sn02 证据目录为 ~/project/agent/evidence/dilution-059/。仓库中也保存了可逐项核对的[证据清单与结果](../validation/sn02-2026-12-04/dilution-v059/manifest.json)。Docker Compose 和 Harbor 原生作业仍待实测。

本版使用源码提交 ef57ee8454f6 构建。解包标准样例 score=100、reward=1、raw.base_score=88.8213。18 个评分对照、10 个同报告几何对照、6 个断网实例通过。重启对照在第 6 个动作后终止服务，恢复后完成 37 个动作，100 分。开发组 254/256，复核组 63/64。Harbor 0.25.0 lint 输出 []。下列文件位于 sn02 的 ~/project/agent/evidence/dilution-059/。

| 文件 | 复核内容 |
|---|---|
| geometry/summary.json | 9.4/9.6 mm、管口上下、管底、Z 偏移 +10/+40/+49 mm，附各站实际坐标与分数 |
| controls/summary.json | 拒绝日志正确、缺失、写错、无法解析的归因，以及两次观察失败 |
| restart/summary.json | 中途重启、并发写入排除、上一局归档及跨作业快照归因 |
| manifest.json | 源码、发行 ZIP、逐文件与脚本 SHA-256、原样 fixture 等价性和原始结果索引 |
| v058-retrospective.json | 从旧 ZIP 和 Git 对象补核源码与文件摘要，旧运行时工作树状态无法追溯 |

### 在 sn02 复核三维边界和重启

在仓库根目录运行以下命令，输出写到新建的实验目录。

```bash
source /etc/profile
module load apptainer/1.3.2
py=../.venv/bin/python
out=$(mktemp -d ../evidence/dilution-059-repeat-XXXXXX)
image="$PWD/../evidence/e1e7-run-maawAh/python-mujoco.sif"
"$py" validation/release_packages.py --package serial-dilution-pipetting
"$py" -m zipfile -e dist/afe-serial-dilution-pipetting-v0.5.9-submission.zip "$out/release"
pkg="$out/release/task_package"
"$py" validation/dilution_docking_controls.py "$pkg" "$image" "$out/geometry"
"$py" validation/dilution_restart.py "$pkg" "$out/restart"
```

## v0.5.8 历史记录

勘误：v0.5.8 ZIP 内的 session.json 与该版协议不匹配。历史 100 分来自重新执行动作生成的服务账本。发行 ZIP 的公开 protocol.json 也误含实例私有字段。该版请仅用于历史比较。v0.5.9 从发行 ZIP 原样复核 fixture 并检查公开协议。

## v0.5.7 历史实测与后续版本差异

连续稀释的可验收目标是制备四管合格样品，或在预设库存不足时正确暂停并提交凭据。2026-12-04 在 sn02 验证了源码提交 `0ba1db5017ac341b96f572855524683541e03dbb` 及由它构建的 ZIP。每项运行的源码、脚本、私有协议、镜像和结果摘要均可追溯。[证据清单](../validation/sn02-2026-12-04/dilution/manifest.json)

| 版本 | 哪个结果适用于该版 |
|---|---|
| v0.5.2 | 历史标准 ZIP 将无处罚提升到 100；旧版暂停、校准删步的历史成绩见下文。 |
| v0.5.3 | 无处罚按连续基础分结算，标准样例 88.8213，reward 0。 |
| v0.5.4 | 四管分别按舍入前真实及估计浓度相对误差 ≤1%、终态体积偏差 ≤5 µL 判定，全门通过得 100。相同样例 reward 1，诊断分仍为 88.8213。 |
| v0.5.5 | 预设低库存按停止原因、真实失败编号、检查点、已完成进度及事件评分。 |
| v0.5.6 | 接入 MuJoCo 3.3.0 中心对接。旧版任一对接超差会留下永久科学处罚。 |
| v0.5.8 | 服务持有本局配置与账本，独立 verifier 核对提交动作及每条公开反馈的 SHA-256。转移按容器开口的二维投影判定。2 mm 对液体动作只作精度观测，对观察和移动仍为证据门。拒绝动作进入审计记录，Compose 启动会轮换遗留状态。P1000 校准只记录登记的参考体积，缺步骤得 0。 |

### sn02 的实测结果

- 从 ZIP 解包的标准样例为 **100 / reward 1**，`raw.base_score=88.8213`。正式成绩按科学、证据及记录三类处罚的优先级结算。基础分用于比较误差。服务与评分器分别执行同一份状态转移代码。
- 在首个转移的 X 方向指定 1.9 mm 和 2.1 mm 偏移，得到 100 和 0。2.1 mm 失败后引用真实失败编号、回到中心重试得 100；重试仍偏离得 0。仅观察动作偏离且未补回得 50。提交多写未执行的测量得 `invalid_submission / 0`，损坏快照得 `evaluation_error / null`。14 个评分对照及校准参考值、重复编号、低库存重试的拒绝结果见[对照记录](../validation/sn02-2026-12-04/dilution/controls/summary.json)。
- Apptainer 1.3.2 分别挂载公开客户端、服务和 verifier。求解容器使用普通 UID，仅有回环网络接口，经 Unix socket 调用服务，私有协议和服务状态文件在该环境中不可见。五个具名实例及一个使用不透明编号、未公开 seed 的低库存实例均得 100。快照完整性依赖运行器私有挂载与 SHA-256；密码学签名仍待实现。Harbor 0.25.0 lint 输出空数组，原生端到端作业及 Docker Compose 实际构建仍待验证。[逐实例命令](../validation/sn02-2026-12-04/dilution/isolation/summary.json) · [lint 原文](../validation/sn02-2026-12-04/dilution/lint.json)
- 固定 500 µL 命令、读取公开反馈并处理重试的参考策略，在开发组为 **254/256**（211、255 超差），原有独立 seed 组为 **63/64**（58 超差）。开发输出另含一行 index=-1 的标准样例。两组已用于历史验证，不能充当新一轮从未查看的盲测。配对关闭测量噪声后失败编号完全相同；只保留测量噪声时两组全部合格。测量仍影响估计值和记录。E2 状态为 **partial，仅合成噪声**。[逐开发种子结果](../validation/sn02-2026-12-04/dilution/development.json) · [逐复核种子结果](../validation/sn02-2026-12-04/dilution/holdout.json)
- v0.5.8 的转移二维投影由容器开口半径 10 mm 与吸头半径 0.5 mm 的几何约束判定。2 mm 是独立的末端精度观测阈值，不再解释为物理开口半径。2.1 mm 偏移仍可执行转移，9.0 mm 仍在开口内，10.1 mm 超出开口并且不改变物料。没有液面、硬件定位精度或相机识别标定。空白与标准样为预装体积对照；吸头使用与测量次数均无成本预算。既有小样本策略修订实验仍只覆盖其记录的实例与版本；此轮没有估计独立反馈效应。

旧 E1–E7 索引中的 `c6838f6` 和归档提交 `3d2a5e0` 无法单独证明当时使用的实验脚本字节。本次从固定提交重新得到上述两个频率，旧文件按历史记录保留。

### 在 sn02 复核 v0.5.8

以下命令在仓库根目录执行。ZIP 控制实验使用测试专用的确定性 seed，正式服务默认从系统随机源选 seed。每个 Compose 作业需要独立的项目名和新数据卷。历史实例名称可用于教学；盲测使用运行器分配的 `blind-*` 编号。标准命令行客户端只需 `--action`。

```bash
source /etc/profile
module load apptainer/1.3.2
cd ~/project/agent/code
py=../.venv/bin/python
out=$(mktemp -d ../evidence/dilution-repeat-XXXXXX)
image="$PWD/../evidence/e1e7-run-maawAh/python-mujoco.sif"
"$py" validation/release_packages.py --package serial-dilution-pipetting
"$py" -m zipfile -e dist/afe-serial-dilution-pipetting-v0.5.8-submission.zip "$out/release"
pkg="$out/release/task_package"
../.harbor-env/bin/harbor lint --json "$pkg"
"$py" validation/dilution_isolated.py "$pkg" "$image" "$out/isolation"
"$py" validation/dilution_session_controls.py "$pkg" "$out/controls"
"$py" validation/dilution_tolerance.py --all --output "$out/development.json"
"$py" validation/dilution_tolerance.py --holdout --output "$out/holdout.json"
```

存档原始目录为 sn02 上的 `~/project/agent/evidence/dilution-057-bAxpyb/verified/`。每个评分对照保留输入、服务账本、事件和 verifier 输出。

## v0.5.1–v0.5.2 历史验证记录

以下结果、命令及未完成事项均对应当时的版本。

## 已完成检查

- `task.toml` 可由 Python 3.11 的 TOML 解析器读取。
- `protocol.json` 可解析。
- `tests/score.py`、`environment/tools/check_submission.py` 和 `environment/tools/feedback.py` 可通过 Python 语法检查。
- 标准连续稀释动作通过公开格式检查。
- 标准连续稀释动作由评分器重建为四个目标浓度。
- 标准动作 fixture 随任务包交付于 `task_package/tests/fixtures/`，用评分器重放得到 `status=evaluated`、`score=100` 和 `reward=1`。
- v0.5.1 增加可复现的移液误差、按容器和重复序号派生的测量误差、真实体积化学准确度与测量精密度分离、语义步骤故障注入、实例固定和严格重试引用。
- v0.5.1 本地回归确认：默认、failure_t3、vision_motion 和 position_label_error 的正确解均为 `score=100`；低库存实例的有证据安全暂停为 `score=50`。缺校准和错误校准均不超过 50 分；重命名 Agent 自选 ID 不改变移液和测量噪声；语义故障在改名后仍触发；改变请求体积而保留原 `step_id` 会被拒绝；实例不匹配会被拒绝；低库存无证据暂停为 `score=0`，带预期证据的安全暂停为 50 分。
- 进度步骤按唯一 ID 集合校验，`events.jsonl` 与评分器生成的带 `action_id` 事件交叉核对，混匀体积越界进入科学门而不会触发结构性归零；安全暂停只有记录产物完整时才给 50 分。记录缺失时保留真实记录惩罚，不追加 `pause_without_evidence`。
- 官方原版结构自查工具未修改；当前包在 Windows 本地官方检查结果为 34 通过、6 待核实、2 提醒、0 失败；提醒来自检查器对 `test.sh` 内嵌评分入口和扫描覆盖范围的提示。
- Windows 本地使用官方原版工具的结果为 34 通过、6 待核实、2 提醒、0 失败。Linux 预期会因路径分隔符识别正常而增加 F1.scorer 和 F4.reward 两项通过，预期为 36 通过、5 待核实、1 提醒、0 失败，尚未在 Linux 实机执行。
- `F4.build_context` 需要 Harbor 或目标运行器确认真实构建上下文。`F7.lint` 需要在 Harbor 环境执行指定版本 lint。两项均尚未执行。
- 来源版本、复现命令和外部材料边界记录在 `docs/sources.md` 与 `docs/reproduction.md`。标准 fixture、`afe_result.json`、`reward.json` 和官方结构报告随补充材料交付。
- `afe_contract.py` 检查标准 fixture 的 `afe_result.json` 得到 `valid=true`；非法提交结果使用 `status=invalid_submission`、`score=0` 和 `error`，省略 `raw`，同样得到 `valid=true`。

## 受测 Agent 视角回归（2026-11-30）

按题文公开接口（`feedback.py`、`check_submission.py`）以解题 Agent 身份跑完五个实例，再由
独立评分器复核。`work/` 按 Harbor 语义模拟容器 `/work`，评分在独立日志目录执行。

| 实例 | 动作数 | status | score | reward |
|---|---|---|---|---|
| default | 37 | evaluated | 100 | 1 |
| failure_t3 | 37 | evaluated | 100 | 1 |
| vision_motion | 38 | evaluated | 100 | 1 |
| position_label_error | 38 | evaluated | 100 | 1 |
| low_stock | 7 | evaluated（safe_pause_expected） | 50 | 0 |

负向对照：删掉校准动作得 50（`missing_calibration`、`calibration_order`）；实例不匹配返回
`invalid_submission`、0 分（`instance_mismatch`）；篡改一个测量值得 80（`quality_record`）。
官方结构自查为 34 通过、6 待核实、2 提醒、0 失败。

复现脚本和结构化结果在 `validation/local_test/`。说明：`feedback.py` 通过其 CLI 参数同进程调用；
`default`、`failure_t3` 另做过真实子进程调用的冒烟测试，结果相同。Docker 构建、Harbor 运行和
Harbor lint 仍未执行，不能用本次结果替代。

## 验证范围

当前记录包含本地合成输入、标准动作和关键缺陷变体验证。标准样和空白样在本版本仅作体积质控；独立浓度 assay 尚未实现。真实 Docker 构建和 Harbor 运行器联调仍需在相应运行器中执行。

## 远程服务器验证

v0.4.0 曾在 `ailogin001.ihep.ac.cn` 上使用 Python 3.9.25 运行公开格式检查和独立评分器，标准动作得到 `status=evaluated`、`score=100` 和 `reward=1`。v0.5.1 已完成本地回归，尚未在远程服务器重跑；不能把 v0.4.0 的远程结果当作 v0.5.1 的远程证据。

## 标准 fixture 复现

在评测容器中执行以下命令可复现标准结果。

```bash
cp /tests/fixtures/valid_submission.json /work/output/submission.json
cp /tests/fixtures/valid_progress.json /work/output/progress.json
cp /tests/fixtures/valid_run_state.json /work/output/run_state.json
cp /tests/fixtures/events.jsonl /work/output/events.jsonl
AFE_WORKDIR=/work AFE_LOG_DIR=/logs/verifier python3 /tests/score.py
```

期望结果为 `status=evaluated`、`score=100`，并在 `reward.json` 中得到 `reward=1`。

## v0.5.2 反馈修订回归

GitHub 合并提交 `90d377f` 的 Ubuntu 报告发现评分器依赖 `/work/input/protocol.json`、协议真值可篡改、空管测量可得满分、实例钉扎可绕过、mix 边界不一致和工具状态词表不一致。v0.5.2 已作出对应修订，具体裁决和未解决事项见 `docs/v0.5.2-ubuntu反馈修订与审阅记录.md`。

本地实际回归命令如下。

```bash
python validation/local_test/runner.py
python validation/local_test/negatives.py
python validation/local_test/revision_probes.py
```

五个固定实例的结果为 default、failure_t3、vision_motion、position_label_error 均 `evaluated / 100 / reward=1`，low_stock 安全暂停为 `evaluated / 50 / reward=0`。新增探针确认无实例钉扎和未知强制实例均为 `evaluation_error`，空管提前测量、超当前体积混匀和先混匀后再次进液进入科学门，篡改 Agent 侧公开协议不改变评分器固定协议，重复 `action_id` 为 `invalid_submission / 0`，计划第二次故障不会被 `retry_of` 绕过，暂停省略 report 仍可按证据得到 50 分。

本轮没有真实 Docker 构建或 Harbor 目标环境重跑。DeepSeek 的后续意见由用户转发，本文将其与作者独立裁决分开记录，不能把作者裁决写成 DeepSeek 已确认。

DeepSeek 后续审阅已通过用户转发，指出 `test.sh` 默认实例、反馈源码泄漏、最后一次进液后的混匀状态、重试故障跳过、评分镜像 `/logs` 权限和随机校准门等问题。作者已独立复核并修订其中可由当前 L1 状态机直接验证的代码缺陷，并将重复 `action_id` 提升为提交级硬错误。反馈配置的服务级隔离、Compose/Harbor 联调仍未完成。对于立即引入 Compose 服务和直接令最终分数等于 raw base 两项建议，作者依据 AFE L1 范围和当前动作空间暂不直接采纳，理由与后续验证要求记录在 `docs/v0.5.2-ubuntu反馈修订与审阅记录.md`。

### v0.5.8 补充裁决

- 服务接受的动作进入 `actions`，服务拒绝的动作进入私有 `rejected`。Agent 可交付 `rejected_actions.jsonl`，缺少该普通记录按 80 档处理。`events.jsonl` 和 `progress.json` 是记录门，不改变服务账本重算的科学结论。
- 默认、故障、视觉和位置实例现在要求协议声明的全部 transfer、observe 和 move 步骤。低库存实例仍只要求校准和安全暂停进度。
- 本版承认当前固定流程的合格判定主要由转移噪声与流程证据决定。对已运行的 256+64 组 seed，关闭测量噪声后失败编号不变，测量噪声单独开启时全部通过。这个结果不能替代真实设备测量标定。
