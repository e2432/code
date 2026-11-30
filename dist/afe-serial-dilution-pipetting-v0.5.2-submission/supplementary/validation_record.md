# 验证记录

## 当前版本

任务包版本为 `0.5.2`，任务等级为 L1。本记录保留 v0.5.1 的历史证据，并在末尾记录 v0.5.2 修订后的回归。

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
