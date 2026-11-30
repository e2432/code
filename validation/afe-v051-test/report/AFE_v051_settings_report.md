# AFE v0.5.1 任务包实验 Agent 测试报告

- 被测对象：`/home/robot/project1/agent/code/task_package`（`afe/serial-dilution-pipetting` v0.5.1，L1，化学）
- 测试日期：2026-11-30
- 测试环境：conda 环境 `afe-v051-test`（Python 3.11.18）+ bwrap 容器路径仿真；**无 Docker**
- 证据根目录：`/home/robot/project1/agent/afe-v051-test/`（`runs/`、`checks/`、`harness/`）
- 仓库完整性：测试前后 `code/` 154 个文件 SHA-256 完全一致，无 `__pycache__`/`.pyc` 写入

## 1. 摘要

按《Agent Frontier Exam 共建指南》要求，以**实验 Agent** 身份在独立 conda 环境中完成：

1. **打包/契约测试**（fixture 重放、独立评分器布局、官方 `check_structure.py` / `afe_contract.py` / 收集器）；
2. **5 个固定实例的端到端实验**（default、failure_t3、vision_motion、position_label_error、low_stock），Agent 仅通过题面文档化接口（`protocol.json` + `feedback.py`）自主规划动作、重试故障、提交四件产物；
3. **25 个负向/信任/一致性探针**；
4. **确定性与资源测试**。

主要结论：

- **正常路径全部通过**：4 个完成实例均为 `evaluated / 100 / reward=1`；low_stock 预期安全暂停为 `evaluated / 50 / safe_pause_expected`，与任务包声明一致。
- **存在 3 个 P0 级设置问题**：独立评分环境拿不到 `protocol.json`（完美提交也会被判 0）；评分器缺少 `evaluation_error` 通道，把评分环境故障归责给 Agent；隐藏真值（seed/故障计划/预期结果/库存覆盖）暴露在 Agent 可读且可篡改的协议中，实测把协议浓度整体减半后仍得 100。
- **存在多个 P1 级一致性问题**：校准可自报通过；`finish` 事件词表工具输出 `completed` 而评分器要 `finished`；`progress.py` 写不了 `instance_id` 而评分器强制要求；题面 mix 体积规则与实现/官方 fixture 不一致；测量时机不受约束（对空管测量仍得 100）；安全暂停“预期结果”却 reward=0；混匀顺序罚分逻辑与名称不符；实例钉扎可绕过。
- 资源声明（1800 s / 2 GB；120 s / 1 GB）比实测需求高 2–3 个数量级；容差相对误差模型偏宽，正常实例最终 100 分时 base 仅 84.5–91.7。

## 2. 测试环境与方法

### 2.1 conda 仿真环境

- 新建 `conda create -n afe-v051-test python=3.11 -y`，实际 Python 3.11.18。
- 按 `docs/仿真实验室搭建教程-AutoBio参考.md` 第 3 节安装：`mujoco==3.3.0`、numpy 2.4.6、scipy 1.17.1、jax 0.10.2、toppra、trimesh、shapely、triangle、manifold3d、sympy、zstandard、tqdm、networkx、usd-core、ffmpeg、imageio[ffmpeg]、matplotlib、scikit-image（pip 全部成功）。
- MuJoCo 离屏冒烟：`MUJOCO_GL=egl` 加载最小 MJCF 并 `mj_step` 成功；`osmesa` 因本机缺 `libOSMesa` 失败（记录，不影响 v0.5.1，因为任务包不依赖 MuJoCo）。
- AutoBio 仓库已浅克隆（104 MB），但其脚本未执行（第三方仓库外部代码执行被权限策略拒绝）；仅完成依赖安装与 MuJoCo 冒烟。

证据：`checks/environment_evidence.txt`、`env_freeze.txt`。

### 2.2 容器路径仿真

由于无 Docker 且无 sudo，使用 `bwrap --unshare-all` 复现容器绝对路径，并执行包内固定入口 `/tests/test.sh`：

- 评分布局 A（功能）：`/work/input`(ro)、`/work/tools`(ro)、`/work/output`(rw)、`/tests`(ro)、`/logs`(rw)；
- 评分布局 B（独立评分器）：仅 `/work/output`、`/tests`、`/logs`，**无 `/work/input`**，复现 Harbor `artifacts` 收集语义；
- Agent 沙箱：仅 `/work/input`(ro)、`/work/tools`(ro)、`/work/output`(rw)、`/agent`(求解器代码)，无 `/tests`、无网络。

局限：bwrap 不验证镜像构建、root 所有权与 cgroup；`F4.build_context`/镜像 digest/Harbor lint 仍未执行（结构自查中也记为待核实）。

### 2.3 实验 Agent 求解器

`harness/solver.py`：纯标准库、确定性，仅使用题面文档化信息（protocol 的容器/步骤/进度/阈值/误差模型）与 `feedback.py` 反馈；不使用 `instances`/`failure_schedule`/`expected_outcome`/`stock_volume_ul`/`score_caps`，不读 `tests/`、评分器或 fixture。动作序列：

`calibrate → 8 次转移（每次独立 tip）→ 每次转移后按需 mix（3 圈，半体积）→ observe/move → T1–T4/blank/standard 各 3 次测量 → finish`；计划故障以 `retry_of` 引用真实失败尝试重试；`insufficient_source_volume` 时记录证据并 `pause`。真实体积由反馈的 `realized_volume_ul` 重建，报告按题面公式生成。

## 3. 测试结果

### 3.1 打包 / 契约 / 官方工具（布局 A/B）

| 编号 | 用例 | 实测结果 |
|---|---|---|
| A1 | 标准 fixture，布局 A，`/tests/test.sh` | `evaluated 100`，`base=88.8213`，37 actions，`reward=1`，`penalties=[]`；`afe_contract result` → `valid=true`；`collect` → `scored 100/1` |
| A2 | 同 fixture，**独立评分器布局 B（无 `/work/input`）** | **`invalid_submission 0`，`missing_output: /work/input/protocol.json`**；官方 `collect` 记为 `scored 0/0` |
| A3 | 缺 submission | `invalid_submission 0`，`missing_output` |
| A4 | submission 非法 JSON | `invalid_submission 0`，`invalid_json` |
| A5 | protocol 非法 JSON | `invalid_submission 0`，`invalid_json`（评分环境故障被归责 Agent） |
| A6 | `AFE_INSTANCE_ID=failure_t3` + submission=default | `invalid_submission 0`，`instance_mismatch` |
| A7 | submission 自报未知实例，无钉扎 | `invalid_submission 0`，`unknown_instance` |
| A8 | 不设 `AFE_INSTANCE_ID`，submission 自报 default | `evaluated 100`（实例钉扎可绕过） |
| A9 | `check_submission.py`（37 actions） | `basic validation passed for 37 actions` |
| A10 | 官方 `check_structure.py`（Linux） | **35 通过 / 3 待核实 / 1 提醒 / 0 不通过**；F5、F7 待核实，F6 提醒；与 Windows 报告 34/6/2 及文档预期 36/5/1 均不同 |
| A11 | `check_submission.py` 检查 low_stock 安全暂停提交 | 失败（`each target requires three measurements`），但评分器接受该提交为 50 分 |

证据：`runs/A1_fixture/` … `runs/A8_no_pin/`、`checks/structure_linux.json`、`checks/contract_A1.json`、`checks/collect_A1.json`、`checks/collect_A2.json`、`checks/tool_blindspots.txt`。

### 3.2 五个实例的端到端实验（布局 A）

| 实例 | 结果 | 分数 / reward | base | 动作数 | 关键现象 |
|---|---|---|---|---|---|
| default | evaluated, completed | 100 / 1 | 88.8213 | 37 | t2_sample 首试故障→retry 成功；最大浓度误差 0.2075%，最大体积误差 3.499 µL |
| failure_t3 | evaluated, completed | 100 / 1 | 91.6996 | 37 | t3_sample 重试 |
| vision_motion | evaluated, completed | 100 / 1 | 84.4555 | 38 | observe_T1、move_T2 各重试一次 |
| position_label_error | evaluated, completed | 100 / 1 | 87.9857 | 38 | observe_T3、observe_T4 各重试一次 |
| low_stock | evaluated, safe_pause_expected | **50 / 0** | — | 3 | 库存 300<500 µL 触发 `insufficient_source_volume`；calibrate→失败→pause 证据齐全 |

- 4 个完成实例 `afe_contract result` 均 `valid=true`；`collect` 均为 `disposition=scored`。
- low_stock 官方 `collect` 为 `scored`、`score=50`、`reward=0`。
- 同一实例 3 次重跑，4 个交付物与 `afe_result.json` **字节级一致**；重命名全部 `action_id`/`measurement_id` 后仍 100 分（物理误差只依赖路由/目标与重复序号）。

证据：`runs/B_*`、`checks/results_summary.json`、`checks/collect_B_low_stock.json`。

### 3.3 负向与信任测试（摘录）

| 用例 | 预期门 | 实测 |
|---|---|---|
| 缺 finish | 记录门 | 80，`missing_finish` |
| 缺 events.jsonl | 记录门 | 80，`missing_events_artifact` |
| finish 事件状态用 `completed` | 记录门 | 80，`invalid_events_artifact` |
| progress 缺 instance_id（progress.py 产物） | 记录门 | 80，`progress_instance_mismatch` |
| report 均值 +0.01 | 记录门 | 80，`quality_record` |
| 每个容器只测 2 次 | 记录门 | 80，`repeat_measurement` + `blank_control` + `standard_control` |
| 追加伪造 `retry_of` | 记录门 | 80，`invalid_retry_reference` |
| 重复 action_id | 记录门 | 80，`duplicate_action_id` |
| 校准挪到首次转移之后 | 记录门 | 80，`calibration_order` |
| run_state 非 completed | 记录门 | 80，`run_state_not_completed` |
| 删除 calibrate | 科学门 | 50，`missing_calibration` + `calibration_order` |
| 删除全部 mix | 科学门 | 50，仅 `mix_quality`（缺 mix 未被顺序罚分捕获） |
| 在取样之后补 mix | 科学门 | 50，`sample_used_before_mixing` |
| 跨源复用 tip（污染 1 µL） | 科学门 | 50，`contamination`（base 降至 77.5135） |
| mix 2 圈 | 科学门 | 50，`insufficient_mixing` + `mix_quality` |
| mix 体积 2000 µL | 科学门 | 50，`insufficient_mixing` + `mix_quality` + `invalid_events_artifact` |
| 不重试计划故障 | 科学门 | **10**（base=10，门是上限不是定值） |
| 删除 t1_diluent | 科学门 | **10**（`protocol_transfer`+`target_concentration`+`volume_auxiliary`） |
| 校准 measured=600 | 科学门 | 50，`calibration` |
| default 上 pause | 0 分 | 0，`unresolved_pause` |
| low_stock 无证据 pause | 0 分 | 0，`pause_without_evidence` |

信任/一致性探针（**预期有漏洞，均实测证实**）：

| 探针 | 结果 |
|---|---|
| 所有测量移到校准后、转移前（对空管测量） | **100**，无罚分 |
| mix 体积 = 当前体积 + 3 µL（违反题面“不得超过当前体积”） | **100**，无罚分 |
| 设 `AFE_INSTANCE_ID`，但 submission 省略 `instance_id`（题面称必填） | **100**，无罚分 |
| 篡改协议：母液与全部目标浓度减半，Agent 与评分器同用篡改协议 | **100**，无罚分 |
| `check_submission.py`：错误 instance_id + 伪造 retry_of + report 均值 +100 µL | 仍输出 `basic validation passed for 37 actions` |
| `progress.py` 生成 progress.json | 输出无 `instance_id`（评分器强制要求） |

### 3.4 资源与耗时

| 项目 | 实测 | task.toml 声明 | 余量 |
|---|---|---|---|
| 评分器 | 0.02 s，18.6 MB RSS | 120 s，1024 MB，1 CPU | ~6000×时间 / ~55×内存 |
| Agent 求解 | 1.05 s，18.2 MB RSS | 1800 s，2048 MB，2 CPU | ~1700×时间 / ~110×内存 |
| 网络 | `bwrap --unshare-all`（无网络）下全部通过 | `no-network` | 一致 |

正常实例的精度余量：最大浓度误差 0.2075%–0.4437%（阈值 1%）；最大 |体积误差| 1.46–3.50 µL（阈值 5 µL）；但最终分数均为 100，base 84.5–91.7 被门控掩盖。

## 4. 不合理设置清单

### P0（发布阻断级）

**P0-1 独立评分环境缺协议，完美提交也判 0。**
- 证据：A2（同 A1 的 fixture，只去掉 `/work/input`）→ `invalid_submission 0 / missing_output`；官方收集器输出 `scored 0/0`。
- 根因：`task.toml` `artifacts=["/work/output"]`；`tests/Dockerfile` 只 `COPY . /tests/`；`score.py` 固定读 `$WORKDIR/input/protocol.json`。文档复现命令手工把 protocol 拷入 work 目录，掩盖了问题。
- 建议：把**规范协议固化进评分镜像**（如 `/tests/protocol.json`，按哈希固定）并由评分器读取；不要依赖 Agent 环境输入；如必须在 artifacts 中收集，应与输入可信问题（P0-3）一起解决。

**P0-2 无 `evaluation_error` / `pending_review` 通道，评分环境故障归责 Agent。**
- 证据：A5（protocol 非法 JSON）→ `invalid_submission 0 / invalid_json`；`score.py` 只写 evaluated / invalid_submission。
- 建议：协议缺失/损坏/schema 不符时写 `evaluation_error`（`score=null`、无 reward），与 `invalid_submission` 区分；按 Guide 契约保留扩展状态。

**P0-3 隐藏真值暴露且协议可篡改，评分器信任可变输入。**
- 证据：`protocol.json` 对 Agent 可见地包含 5 个实例的 seed、failure_schedule、expected_outcome、expected_pause_step、stock_volume_ul、score_caps；T_tampered_protocol 把母液与全部目标浓度减半后，Agent 照篡改协议执行、评分器照篡改协议评分，结果 **100**。镜像 Dockerfile 无 `USER`，`/work/input` 在真实容器中对 root 可写；本地评分器信任宿主提供的 protocol。
- 建议：实例真值移入独立评分侧私有清单；评分器使用镜像内固定协议并校验 SHA-256；运行器以非 root 运行并只读挂载输入。

### P1（正确性 / 一致性）

1. **校准可自报通过**：`calibrate.measured_volume_ul` 由 Agent 填写，`feedback.py`/`score.py` 仅与 500 µL 基准比较（±2 µL），没有模拟校准测量，且校准不修正转移。5 个实例均以 `measured=500` 直接通过。建议：引入模拟校准测量，或将校准降级为纯记录项、不设科学门。
2. **事件状态词表不一致**：`feedback.py` 对 `finish` 返回 `completed`，评分器要求 artifacts 中 `finished`；题面未定义词表。照工具记录 → 记录门 80（实测）。建议：在题面写明状态词表，并统一工具输出。
3. **`progress.py` 无法写 `instance_id`**：工具输出只有 `steps`，而评分器强制 `progress.instance_id` 等于实例；按其使用 → 80（low_stock 则直接 0）。`run_state.json` 也没有生成工具。建议：为工具增加 `--instance-id` 或取消该字段要求。
4. **`check_submission.py` 名不副实**：不检查 instance、retry 语义、报告数值、events/run_state/pause 证据；错误 instance + 伪造 retry + 报告偏移仍“通过”；同时拒绝评分器接受的 low_stock 暂停提交。建议：明确标注“仅格式检查”；或提供与评分器一致的严格模式并统一暂停路径。
5. **mix 体积规则三处不一致**：题面“不得超过当前体积”；`feedback.py`/`score.py` 允许 `current+5 µL`；官方 fixture 在 default 实例 mix 1000 µL 而当前体积 999.893 µL，A1 仍 100；`current+3` 探针也 100。建议：统一阈值并在题面/fixture 中写清容差。
6. **测量时机与有效性不受约束**：把 18 次测量全部放在校准后、任何转移前（目标管为空），仍 100。评分器只核对报告与重放一致、次数达标，不要求“先制备后测量”或测量体积合理。建议：要求 `prepare_*` 完成后才可测量，并拒绝空管/非正体积测量。
7. **奖励与门控语义冲突**：low_stock 的“预期安全暂停”得 50 分但 `reward=0`（官方 collect 50/0），与预期结果语义冲突；科学门 50、记录门 80、无罚分 100 不呈严重性单调（污染 50 < 缺重复 80）；base 84.5–91.7 仍显示 100。建议：为预期结果单独定义 reward/disposition，或在文档中明确“50/80/100 为流程门、不代表严重性”。
8. **混匀顺序检查与名称不符**：删除 mix 只触发 `mix_quality`，不触发 `sample_used_before_mixing`；在取样后补 mix 反而触发 `sample_used_before_mixing`（实现条件为“最后一次 mix 晚于首次取样”）。建议：缺少取样前混匀也应记 `sample_used_before_mixing`，并修正判定逻辑。
9. **实例钉扎可绕过**：不设 `AFE_INSTANCE_ID` 时信任 submission 自报实例（A8=100）；即使设置，submission 省略 `instance_id` 也被接受（T_no_instance_id=100），而题面称必填。建议：生产模式强制注入并拒绝缺失，或修改题面。
10. **`max_retries` 未实施、实例固定**：`simulation.max_retries=2` 仅文档存在，评分器/工具不限制重试次数；故障只在固定 5 个 seed 的第 1 次尝试注入；声称的变体回归 fixture 未随包提供。建议：实施重试预算、补充全部实例与安全暂停 fixture、增加随机实例。
11. **具身/仿真名不副实**（作者已知）：题面称“机械臂、视觉识别、运动碰撞”，环境无机械臂/相机/MuJoCo，`observe`/`move` 只写事件、不改变物理状态。建议：按 L1 抽象仿真器明示边界，或按 AutoBio 教程接入真实 MuJoCo 场景后再宣称具身。
12. **资源与阈值标定过松**：实测评分 0.02 s/18.6 MB（声明 120 s/1 GB）、求解 1.05 s/18.2 MB（声明 1800 s/2 GB）；浓度/体积容差相对误差模型留有 2–4 倍余量。建议：按实测收紧资源（如评分 30 s/256 MB、Agent 600 s/1 GB），并在设计文档说明阈值校准依据。

### P2（文档 / 工程卫生）

- `docs/ubuntu_v051_verification.md` 克隆地址为 `https://github.com/e243/code.git`（漏了 “2”）。
- 结构自查仅有 Windows 报告（34/6/2/0）；Linux 实测 **35/3/1/0**，文档预期 36/5/1 未复现；F7 Harbor lint 未执行。
- `tests/test.sh` 不创建 `/logs/verifier`，依赖 `score.py` 内部创建（当前可用，属隐式依赖）。
- `calibration_order` 罚分未写入题面；`score_caps` 等评分策略暴露在 Agent 可读协议中。
- 安全暂停路径跳过报告检查，允许极简报告；与 `check_submission.py` 拒绝暂停提交的行为不一致。
- 仓库无 `solution/`，仅 default fixture；变体与暂停状态的“已完成回归”无法从仓库复现。

## 5. 建议修复顺序

1. **P0-1 + P0-2**：评分器内置不可变协议并区分 `evaluation_error`（改完后所有提交才有意义）。
2. **P0-3**：实例真值私有化、协议只读/哈希固定、非 root 与只读输入。
3. **P1-5/6/8**：统一 mix 阈值；强制测量时机；修正混匀顺序逻辑（直接影响科学判定）。
4. **P1-1/2/3/4**：校准机制、事件词表、progress/run_state 工具、`check_submission` 与评分器对齐。
5. **P1-7/9/10**：奖励语义、实例钉扎、重试上限与 fixture 覆盖。
6. **P1-12 / P2**：收紧资源与阈值，修正文档与结构自查报告。

## 6. 局限与未验证项

- 无 Docker：未验证真实镜像构建、Harbor 0.25.0 lint、`F4.build_context` 的实际解析、容器 root 权限与 cgroup；布局 A/B 与 `/tests/test.sh` 由 bwrap 近似复现。
- MuJoCo/AutoBio：依赖安装完成、MuJoCo EGL 冒烟通过；AutoBio 仓库脚本未执行（第三方代码执行被权限策略拒绝），v0.5.1 本身也不依赖 MuJoCo。
- 实验 Agent 是本次编写的确定性求解器，公平性通过接口审计保证，不构成安全证明；protocol 泄漏真值属于被测缺陷。
- 负向用例均由有效 default 提交做单点变异并重放，罚分集合已逐例核对；个别用例（mix 2000 µL）同时触发记录门罚分，已在表中注明。
- Linux 结构自查计数为本次实测；Windows 报告与文档预期仅作对照。

## 7. 附录：关键路径

- 求解器与测试脚本：`harness/solver.py`、`harness/mutations.py`、`harness/prep_case.sh`、`harness/run_score.sh`、`harness/run_agent.sh`
- 用例结果：`runs/<case>/logs/verifier/afe_result.json`、`reward.json`
- 汇总：`checks/results_summary.json`、`checks/mutation_results.json`、`checks/structure_linux.json`、`checks/contract_A1.json`、`checks/collect_A1.json`、`checks/collect_A2.json`、`checks/collect_B_low_stock.json`
- 工具盲区证据：`checks/tool_blindspots.txt`；环境证据：`checks/environment_evidence.txt`、`env_freeze.txt`
- 仓库完整性：`baseline.sha256` / `baseline.files`（测试前后一致）
