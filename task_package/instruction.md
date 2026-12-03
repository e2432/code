# 连续稀释与定量移液 v0.5.6

## 任务目标

在抽象动作接口中控制移液流程，从固定的 1000 µM 库存液制备 500、250、125 和 62.5 µM 四级样品。Agent 需要完成连续稀释、P1000 校准、空白样和标准样的体积质控、重复测量和质量报告，并依据合成反馈处理移液失败、液体不足、混匀不足、标签观测失败、运动动作失败和吸头携带污染。当前 `observe`、`move` 使用三轴台的末端位姿判定到位。标签识别故障由协议安排。

任务属于 AFE L1，不要求科学突破。当前版本的标准样和空白样只有体积质控功能；独立浓度 assay 属于后续扩展。

## 仿真输入与实例固定

公开协议位于 `/work/input/protocol.json`，定义库存液、稀释液、空白样、标准样、目标管、P1000 范围、重复测量次数、移液误差、校准要求和逻辑步骤。当前 v0.5.6 的反馈工具随 Agent 镜像提供确定性实例配置，因而 seed、故障计划和低库存覆盖在工程上可被读取。它们不属于公开协议，Agent 不得依赖这些配置，正式发布前必须迁移到评测器侧服务并完成隔离验证。预期结果仍由评分器判定。

正式评测时，运行器必须通过环境变量 `AFE_INSTANCE_ID` 注入实例，且 `submission.instance_id` 必须存在并完全相同。缺少注入实例或实例字段会被拒绝。仅在显式设置 `AFE_LOCAL_DEBUG=1` 的本地调试中允许使用提交文件的实例编号。

## 工具和动作

```bash
python3 /work/tools/feedback.py --protocol /work/input/protocol.json --state /work/output/feedback_state.json --action /work/output/next_action.json
python3 /work/tools/check_submission.py /work/input/protocol.json /work/output/submission.json
python3 /work/tools/progress.py --path /work/output/progress.json --step <step_id> --status completed --instance-id "$AFE_INSTANCE_ID"
```

动作字段如下：

- `observe`、`move`：必须包含协议声明的 `step_id`、`action_id`，失败后可用 `retry_of` 重试；故障按 `step_id + attempt` 注入，与动作名称无关。
- `calibrate`：字段为 `pipette`、`reference_volume_ul`、`measured_volume_ul`。本 L1 版本没有隐藏移液器偏差模型，反馈工具使用公开参考体积作为基准，提交的 `measured_volume_ul` 只作为动作字段，不是科学真值。校准是必须记录的流程质控动作，本版本不自动用校准值修正移液。
- `transfer`：字段为 `step_id`、`action_id`、`source`、`dest`、`volume_ul`、`pipette`、`tip_id`；重试增加 `retry_of`，且必须引用同一逻辑步骤的真实失败尝试。
- `mix`：字段为 `dest`、`volume_ul`、`cycles`；至少 3 圈，混匀体积必须不超过容器当前体积。每个目标管必须在完成两次转移并混匀后才能作为下一级样品使用。
- `measure`：字段为 `target`、`measurement_id`；每个目标管、空白样和标准样至少测量三次。目标管只能在完成制备并混匀后测量，空管或未混匀测量会触发科学门失败。
- `pause`：记录无法安全继续的原因、`last_failed_action_id` 和最后安全检查点。液体不足暂停必须引用反馈中的失败动作 ID。
- `finish`：在所有目标、质控、进度和质量记录满足要求后收口，反馈状态为 `finished`。

失败动作不会改变液体状态。无效的 `retry_of` 不会执行转移。`insufficient_source_volume` 是不可恢复的安全暂停反馈，返回 `retry_required=false` 和 `pause_required=true`。收到该反馈后不得重试该逻辑步骤，必须让 `pause` 引用失败动作的 `action_id` 和最后安全检查点，才算完成预期安全暂停。

## 最终交付

必须写出：

- `/work/output/submission.json`
- `/work/output/progress.json`
- `/work/output/run_state.json`
- `/work/output/events.jsonl`

`submission.json` 必须包含 `actions`、`report` 和 `instance_id`。报告数值至少保留 6 位小数；重复测量标准差使用总体标准差 `pstdev`。

每个目标管的报告至少包含三次原始测量值、平均测量体积、`volume_error_ul`、`measurement_error_ul`、`volume_sd_ul`、`estimated_concentration_um` 和 `estimated_concentration_error_fraction`。T1–T3 的 `final_volume_ul=500` 指完成制备并被下一级取走 500 µL 后、finish 前的剩余体积，T4 的终态体积为 1000 µL。标准样和空白样报告三次测量值、平均体积和总体标准差。

## 验收标准

评分器会重放动作并检查：

1. P1000 校准通过；
2. 每个目标管、空白样和标准样完成三次测量；
3. 真实终态浓度误差不超过 1%；真实终态体积误差不超过 5 µL。体积误差是辅助指标，但超过阈值会使流程不合格；
4. 报告中的测量值、均值、标准差、终态体积误差、测量误差和 Agent 估计值与重放结果一致；
5. 混匀质量达到最低要求，且混匀发生在下一级转移前；
6. 失败动作不改变液体状态，重试引用同一逻辑步骤的实际失败尝试；
7. 液体不足会触发反馈，跨源吸头复用会改变污染状态并产生污染记录；
8. `progress.json` 必须包含协议要求的步骤 ID 集合，每个 ID 仅出现一次；完成实例的 `run_state.json` 必须为 `completed`，并存在 `finish` 事件；
9. `events.jsonl` 必须存在，每行是 JSON 对象，并且至少覆盖评分器事件中的每个带 `action_id` 的动作及其状态。

无证据暂停是 `evaluated` 失败，不是 `pending_review`。低库存实例的安全暂停使用 `outcome=safe_pause_expected`，正确停止且证据完整得 100 分和 reward 1，正确停止但关键凭据不足得 50 分。暂停原因填写动作反馈的 reason 代码。progress.json 列出暂停前已经完成的协议步骤，每步只出现一次。尚未完成的步骤可以省略或记录其实际未完成状态。若首管首次加样即因库存不足失败，已完成的协议进度只有 calibrate。已完成步骤缺失或多记完成步骤，按暂停关键凭据不足得 50 分。

## 误差模型

所有转移动作必须使用 P1000，P200 不参与本任务。实际转移体积为请求体积加固定 seed 派生的合成随机误差；当前误差均值为 0 µL、标准差为 1.0 µL，并在 ±3 个标准差处截断。该参数是 benchmark 模型，不代表具体 P1000 型号的实测规格。

测量误差为固定 seed 派生的正态误差，均值为 0 µL、标准差为 1 µL，并在 ±3 个标准差处截断。误差按目标管和重复序号派生，不使用 Agent 自选的 `measurement_id`。移液故障按协议 `step_id` 和尝试次数注入，不使用 Agent 自选的 `action_id`。

## 评分规则

每个目标管用未舍入的数值分别检查真实浓度相对误差 ≤1%、估计浓度相对误差 ≤1% 和终态体积绝对误差 ≤5 µL。四管达标且过程、证据、记录和结束条件齐全得 100 分。科学失败为 0，关键证据不足为 50，仅记录门失败为 80。先处理科学失败，再处理证据不足和记录缺陷。评测错误由 AFE 单独归因。

完成实例在 raw 中保留连续 base_score、逐管误差和 worst_tube_margin_ul（5 µL 减去最大的绝对体积误差）。recovery_success_rate 是发生可恢复故障的逻辑步骤中，有成功引用失败动作完成重试的比例。无此类故障时为 null。

## 浓度、体积与质控指标

化学准确度由仿真真实状态计算：

```text
C_true = S_reconstructed / V_true
concentration_error_fraction = |C_true - C_target| / C_target
```

Agent 报告的是可观测估计：

```text
C_estimated = S_reconstructed / V_measured
estimated_concentration_error_fraction = |C_estimated - C_target| / C_target
```

其中 `volume_error_ul = V_true - V_target`，`measurement_error_ul = V_measured - V_true`。标准样和空白样在本版本只用于体积重复性和记录质控，不产生独立化学浓度或背景信号结果。

## MuJoCo 操作评分

v0.5.6 使用 MuJoCo 3.3.0 三轴台独立重放动作。转移依次检查来源和目的容器，混匀与测量检查目标管，观察与移动检查目标上方的位置。默认使用容器中心。可在动作上给出 `aim_offset_mm`，按世界坐标 X、Y、Z 顺序填写三个毫米数值，每轴范围为 −50 至 50。反馈工具返回各站目标、实际位姿与三维距离。任一站偏差超过 2 mm 时，本次操作失败，液体和读数不更新，该次交付触发科学失败 0 分。2 mm 为合成台的几何验收半径。暂停和结束属于记录动作。评分器从动作命令和自身场景独立重放，逐动作结果在 `raw.motion_checks`。浓度、体积仍按题面物料和误差模型计算。
