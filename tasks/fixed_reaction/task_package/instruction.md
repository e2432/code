# 固定配方化学反应任务

版本 v0.1.7-alpha，AFE L1。Agent 按固定水相沉淀配方完成加料、搅拌、检查点取样、过滤、洗涤、干燥和称量，判断批次是否达到预设过程规格。反应式为 CaCl2(aq)+Na2CO3(aq)→CaCO3(s)↓+2NaCl(aq)。本任务不宣称真实化学终点、反应机理或普遍产率。

动作包括 `observe`、`measure_reagent`、`dispense`、`stir`、`sample_aliquot`、`filter_aliquot`、`measure_blank`、`measure_residual_ca`、`measure_turbidity`、`filter`、`wash`、`tare_filter`、`dry`、`weigh_product`、`pause`、`finish`。双空白必须分别使用 `BLK-C`（水+Na2CO3）和 `BLK-A`（水+CaCl2）。检查点、恒重、保留产率和双空白均由服务观测重算，提交的产率只作一致性核对。阈值、损失模型、加速干燥和 Harbor 回放仍待验证。

浊度在 30、60、120 s 分别调用一次。上下部残余离子、两种空白、皮重和两次产物毛重均各自对应成功动作及唯一 measurement_id。以最后一次毛重减滤膜皮重计算净质量，再除以 1.001 g，填入 retained_yield_fraction。按公开十进制称量读数计算，产率合格区间 [0.92, 1.02] 包含两个端点。候选恒重条件为相邻末两次毛重差 ≤0.002 g。

评测使用成对的有限合成样品。请对每次运行的公开读数作判断，记录对应的测量证据。

本版已实现两种批次判定。检查点和后处理规格合格时，`result` 填 `reaction_passed`。检查点通过而后处理的保留产率不合格时，填 `postprocess_failed`。两种结果都须提交从实测毛重、皮重和名义理论质量计算的 `retained_yield_fraction`。残余钙、浊度和空白响应的数值字段均为 `value`，分别按位置、时刻或空白编号区分。

首次取样或检查点读数之前，累计成功搅拌至少 120 秒。评分器从服务动作账本重算时长。

对 CaCl2、Na2CO3 各用 measure_reagent 核对 0.2 mol/L，再用 dispense 写 reagent 和 volume_ml，每种一次 50 mL。服务按两种溶液中较少的投入量计算产物。累计搅拌 120 秒后分别取 upper、lower，filter_aliquot 后测双位置、双空白及三时刻浊度。先 tare_filter 称空滤膜，再 filter、wash、dry，连续取得两次毛重后 finish。总请求上限 100。

运行器注入 AFE_INSTANCE_ID。公开协议在 /work/input/protocol.json。将含 type、唯一 action_id 和动作参数的 JSON 写入 /tmp/action.json，执行 python3 /work/tools/reaction_client.py --action /tmp/action.json。记录返回的观测和动作。最终将 UTF-8 JSON 写入 /work/output/submission.json，含 instance_id、按序的 actions（每项含 action_id 和 type）及上述科学报告字段。主分 100 表示完成本版有限合成任务。

default 和 sample_b 是教学样例。正式盲测可由运行器指定 blind-* 实例编号，服务端为该会话抽取隐藏样品，评分器使用本局服务快照核对。

过程交付同在 /work/output。run_state.json 含 instance_id 和 status=completed。progress.json 含 instance_id 和 steps 数组，每项 id 是按序的 action_id。events.jsonl 每行记录同序的 action_id、type。动作凭据由评分器与服务账本逐项核对。
