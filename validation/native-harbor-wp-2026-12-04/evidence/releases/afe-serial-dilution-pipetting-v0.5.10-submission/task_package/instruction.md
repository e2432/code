# 连续稀释与定量移液 v0.5.10

## 任务目标

在抽象动作接口中控制移液流程，从固定的 1000 µM 库存液制备 500、250、125 和 62.5 µM 四级样品。Agent 需要完成连续稀释、P1000 校准、空白样和标准样的体积质控、重复测量和质量报告，并依据合成反馈处理移液失败、液体不足、混匀不足、标签观测失败、运动动作失败和吸头携带污染。当前 `observe`、`move` 使用三轴台的末端位姿判定到位。标签识别故障由协议安排。

任务属于 AFE L1，不要求科学突破。当前版本的标准样和空白样只有体积质控功能；独立浓度 assay 属于后续扩展。

## 仿真输入与实例固定

本版发行号为 v0.5.10，实验协议沿用 v0.5.9。公开协议位于 `/work/input/protocol.json`，定义库存液、稀释液、空白样、标准样、目标管、P1000 范围、重复测量次数、移液误差、校准要求和逻辑步骤。评测服务持有本局 seed、故障计划、库存和动作账本。客户端只提交动作并接收本次观测。教学实例名称和历史 fixture 可公开复现。正式服务默认独立生成本局 seed。盲测使用运行器提供的 `blind-*` 编号，服务从完整流程实例族独立抽取，Agent 只收到本局编号和操作反馈。

正式评测时，运行器必须通过环境变量 `AFE_INSTANCE_ID` 注入实例，且 `submission.instance_id` 必须存在并完全相同。缺少注入实例或实例字段会被拒绝。仅在显式设置 `AFE_LOCAL_DEBUG=1` 的本地调试中允许使用提交文件的实例编号。

## 工具和动作

```bash
python3 /work/tools/feedback.py --action /work/output/next_action.json
python3 /work/tools/check_submission.py /work/input/protocol.json /work/output/submission.json
python3 /work/tools/progress.py --path /work/output/progress.json --step <step_id> --status completed --instance-id "$AFE_INSTANCE_ID"
```

动作字段如下：

- `observe`、`move`：必须包含协议声明的 `step_id`、`action_id`，失败后可用 `retry_of` 重试；故障按 `step_id + attempt` 注入，与动作名称无关。
- `calibrate`：登记 P1000 和公开参考体积 500 µL。在转移前执行。服务记录到位和参考值；无独立偏差测量或校正分。旧动作的 `measured_volume_ul` 兼容读取，不参与评分。
- `transfer`：字段为 `step_id`、`action_id`、`source`、`dest`、`volume_ul`、`pipette`、`tip_id`；重试增加 `retry_of`，且必须引用同一逻辑步骤的真实失败尝试。
- `mix`：字段为 `dest`、`volume_ul`、`cycles`；至少 3 圈，混匀体积必须不超过容器当前体积。每个目标管必须在完成两次转移并混匀后才能作为下一级样品使用。
- `measure`：字段为 `target`、`measurement_id`；每个目标管、空白样和标准样至少测量三次。目标管只能在完成制备并混匀后测量，空管或未混匀测量会触发科学门失败。
- `pause`：记录无法安全继续的原因、`last_failed_action_id` 和最后安全检查点。液体不足暂停必须引用反馈中的失败动作 ID。
- `finish`：在所有目标、质控、进度和质量记录满足要求后收口，反馈状态为 `finished`。

服务拒绝的请求不会进入执行账本，但会进入私有 `rejected` 审计记录。

失败动作不会改变液体状态。无效的 `retry_of` 不会执行转移。`insufficient_source_volume` 是不可恢复的安全暂停反馈，返回 `retry_required=false` 和 `pause_required=true`。收到该反馈后不得重试该逻辑步骤，必须让 `pause` 引用失败动作的 `action_id` 和最后安全检查点，才算完成预期安全暂停。

## 最终交付

必须写出：

- `/work/output/submission.json`
- `/work/output/progress.json`
- `/work/output/run_state.json`
- `/work/output/events.jsonl`
- `/work/output/rejected_actions.jsonl`，每行一个 JSON 对象，字段为 {"action": 原请求对象, "response": 服务返回的拒绝对象}，保持请求顺序。比较解析后的内容，允许空格及对象字段顺序变化。有拒绝记录时漏交、损坏或不匹配均按普通记录缺陷处理，其余门通过时得 80 分。`submission.json.actions` 只包含服务接受并执行的动作。

`submission.json` 必须包含 `actions`、`report` 和 `instance_id`。报告数值至少保留 6 位小数；重复测量标准差使用总体标准差 `pstdev`。

每个目标管的报告至少包含三次原始测量值、平均测量体积、`volume_error_ul`、`measurement_error_ul`、`volume_sd_ul`、`estimated_concentration_um` 和 `estimated_concentration_error_fraction`。T1–T3 的 `final_volume_ul=500` 指完成制备并被下一级取走 500 µL 后、finish 前的剩余体积，T4 的终态体积为 1000 µL。标准样和空白样报告三次测量值、平均体积和总体标准差。

## 验收标准

评分器先核对服务导出账本与提交的全部动作，逐次重放并核对公开反馈摘要，再检查：

1. 转移前完成 P1000 参考体积登记；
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

v0.5.10 使用 MuJoCo 3.3.0 三轴台独立重放动作。转移依次检查来源和目的容器，混匀与测量检查目标管，观察与移动检查目标上方的位置。默认使用容器中心。可在动作上给出 `aim_offset_mm`，按世界坐标 X、Y、Z 顺序填写三个毫米数值，每轴范围为 −50 至 50。反馈工具返回各站目标、实际位姿与三维距离。转移、混匀、测量和参考登记检查径向及轴向。未指定偏移时尖端目标在开口下 1 mm。以实际尖端坐标验收，必须严格低于管口、高于管底（本合成圆柱高 50 mm）。来源和目的均通过后才转移。吸头中心到目标中心的径向偏差加吸头半径必须不超过 10 mm 的容器开口半径。对上述操作，2 mm 是独立的末端精度观测阈值，超过它但仍在开口内的转移可以执行并在 `raw.motion_checks` 标记 `precision_passed=false`。超过开口的转移不改变物料，未恢复得 0 分。观察和移动超过 2 mm 属于证据失败，未恢复得 50 分。对接失败会返回失败编号和 `retry_required`，允许在可重试时以新 ID、相同语义、修正的瞄准偏移引用原失败一次。第二次对接失败返回不可重试。库存不足仍需安全暂停。

本版重复测量有次数下限，吸头和测量次数均无资源上限。空白和标准管已预装，各自只检验体积读数与记录。资源优化、仪器偏差校正及独立浓度 assay 尚待另设实验。
液体操作在有效空间内按同一体积误差模型执行。近壁吸液损失、挂壁和弯月面高度尚待标定。
