# 固定配方化学反应任务

版本 v0.1.6-alpha，AFE L1。Agent 按固定水相沉淀配方完成加料、搅拌、检查点取样、过滤、洗涤、干燥和称量，判断批次是否达到预设过程规格。反应式为 CaCl2(aq)+Na2CO3(aq)→CaCO3(s)↓+2NaCl(aq)。本任务不宣称真实化学终点、反应机理或普遍产率。

动作包括 `observe`、`measure_reagent`、`dispense`、`stir`、`sample_aliquot`、`filter_aliquot`、`measure_blank`、`measure_residual_ca`、`measure_turbidity`、`filter`、`wash`、`tare_filter`、`dry`、`weigh_product`、`pause`、`finish`。双空白必须分别使用 `BLK-C`（水+Na2CO3）和 `BLK-A`（水+CaCl2）。检查点、恒重、保留产率和双空白均由服务观测重算，提交的产率只作一致性核对。阈值、损失模型、加速干燥和 Harbor 回放仍待验证。

浊度在 30、60、120 s 分别调用一次。上下部残余离子、两种空白、皮重和两次产物毛重均各自对应成功动作及唯一 measurement_id。以最后一次毛重减滤膜皮重计算净质量，再除以 1.001 g，填入 retained_yield_fraction。按公开十进制称量读数计算，产率合格区间 [0.92, 1.02] 包含两个端点。候选恒重条件为相邻末两次毛重差 ≤0.002 g。

评测使用成对的有限合成样品。请对每次运行的公开读数作判断，记录对应的测量证据。

本版已实现两种批次判定。检查点和后处理规格合格时，`result` 填 `reaction_passed`。检查点通过而后处理的保留产率不合格时，填 `postprocess_failed`。两种结果都须提交从实测毛重、皮重和名义理论质量计算的 `retained_yield_fraction`。残余钙、浊度和空白响应的数值字段均为 `value`，分别按位置、时刻或空白编号区分。

首次取样或检查点读数之前，累计成功搅拌至少 120 秒。评分器从服务动作账本重算时长。
