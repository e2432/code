# DeepSeek 第三轮问题：多孔板实现门槛

本轮请给出可直接实现和回放的合同。回复中的每个分数必须是唯一值，不能写“0/50”。

## Q1 — 正确的板图和动作计数

孔位纠正为 35 孔。请确认 12 standard、15 unknown（含 3 boundary）、3 positive QC、2 matrix negative、2 blank、1 spare 的板图，并进一步给出逐动作计数。`plate_read` 是板级动作，不能按孔重复计算。动作表必须包含 dispense、吸头切换、mix、两次 plate_read、observe/move/incubate/finish、故障和重试。

➡️ 推荐答案：接受 35 孔板图，重新按 API 动作语义计算 `max_actions`。24 个吸头只有在来源批次、污染规则和重试换头规则冻结后才能计算。

---

## Q2 — 三层数据边界

请给出服务私有状态、评分快照和 Agent 可见 API 的字段白名单。明确 `unknowns`、raw seed、failure schedule、完整板状态、`expected_outcome`、读数和 QC 各自属于哪一层，并说明签名/哈希如何绑定协议版本和实例。

➡️ 推荐答案：服务保留完整私有状态，评分快照只保留评分所需投影和签名，Agent 只获得公开协议与实际读数。任何缺签名、协议哈希不匹配或 schema 版本错误的快照都返回 `evaluation_error`。

---

## Q3 — 每孔状态转移

请给出 `dispense`、`mix_plate`、`incubate`、`plate_read` 的字段级状态转移，尤其是最后一次 incoming 后混匀状态如何重置，读板如何产生噪声、饱和和 QC，第二次读板如何计费。

➡️ 推荐答案：每孔保存体积、样品、污染、最后一次加样索引、最后一次混匀索引和质量。加样后清除混匀状态，读板只使用服务状态。评分器不得复制独立信号模型。

---

## Q4 — 真值表唯一分数

请给出 `completed`、`qc_rejected`、`reader_not_ready`、`insufficient_budget`、`safe_stop`、`budget_exhausted`、记录门失败和证据不足的完整表格。每行给实例预期、科学门、记录门、唯一分数或 `evaluation_error`。

➡️ 推荐答案：预设计非结果且证据完整为 100，科学结论错误为 0，证据不足为 50，记录门失败为 80，服务/快照错误为 `evaluation_error`。正常实例自致非结果不得因名称正确而满分。

---

## Q5 — 重试和读板预算

请定义 `step_id`、`attempt`、`retry_of`、`max_retries`、计划故障和读板预算的精确关系。第三次 `plate_read` 是服务硬拒绝、记录门失败还是科学门失败？请给唯一 `error.code` 和分数。

➡️ 推荐答案：每次启动读板即消耗预算并留下事件。超预算服务拒绝，评分器按真值表给唯一失败结果。计划故障不能被 `retry_of` 绕过，重复 ID 为 `invalid_submission`。

---

## Q6 — 报告引用和伪造探针

请定义报告如何引用 `read_id`、孔位、观测哈希和服务端估计。伪造 signal、伪造 category、伪造 QC 拒绝、篡改读板次数分别应返回什么状态和唯一分数？

➡️ 推荐答案：报告只能引用真实 `read_id` 和快照观测，评分器重算 signal/QC/category。伪造观测和哈希是 `invalid_submission`，错误类别是科学门失败，合格板主动拒绝不得满分。

---

## Q7 — 标定和入 E1 门槛

请给出 B、噪声、S_max、RMS、阳性 QC、空白阈值和预算冻结的最小实验表。每项列样本量、seed 分离、估计量、置信界、通过标准和失败后的状态。特别说明 100 calibration/200 holdout 是否足以支撑“95% CI 上限 ≤1%”的误拒绝声明，若不足请增加样本量或改写为工程验收标准。

➡️ 推荐答案：所有候选参数保持 `pending_calibration`，直至独立 holdout 达到预设误拒绝和漏放行标准。seed 数本身不是通过条件。
