# 多孔板生物实验任务

版本 v0.1.5-alpha，等级 AFE L1。本版采用确定性的合成仪器模型。

目标是按公开终点荧光 SOP 完成 96 孔板的加样、混匀、孵育和读板，使用预装标准孔的曲线及五个未知样的复孔读数，对五个未知样品输出 below_threshold、above_threshold 或 indeterminate。结果只适用于本任务合成模型和有限实例族。

板状态、隐藏浓度、噪声、故障计划和预算由 reader 服务维护。Agent 只能调用 /work/tools/reader_client.py，不能读取服务目录或真值快照。公开协议在 /work/input/protocol.json。

动作类型为 observe_plate、move_plate、pick_tip、dispense、mix_plate、incubate、plate_read、pause、finish。每个动作有唯一 action_id 和 step_id，重试用 retry_of 引用真实失败动作，plate_read 最多两次。

标准曲线点为 0、20、40、80、160、240 µM，阈值 T=100 µM。当前 alpha 使用 B=8 µM 作为候选运行参数，状态为 pending_calibration，不是已验证的统计结论。估计值低于 92 为 below_threshold，高于 108 为 above_threshold，其余为 indeterminate。正式发布前必须用派生 seed 标定 B。报告值和类别必须与评分器从服务快照重算的结果一致。标准 fixture 使用远离阈值的未知样品，边界样品只保留在标定或敏感性 fixture 中。

交付 submission.json、progress.json、run_state.json 和 events.jsonl。服务启动、导出或快照读取失败属于 evaluation_error。本版使用解析读板模型和抽象板位动作，不模拟真实机械臂、液面动力学或真实生物反应。

当前公开孔图有 12 个标准孔和 15 个未知复孔。末次读板必须逐孔覆盖，重复行不能补足缺孔。没有执行读板按流程缺失评分；提交的 report 应为 JSON 对象。

评测使用成对的有限合成样品。请对每次运行的公开读数作判断，记录对应的测量证据。

12 个标准孔已预装。取吸头后，按公开孔图对全部 15 个未知孔执行 dispense，填写 well_id、对应的 sample_id 和有限正数 volume_ul。末次有效读板时核对服务已接受的逐孔加样记录。漏孔、错样、无吸头加样或读后补加均不能满足该孔要求。独立阳性 QC、基质阴性和试剂空白的判据待标定。

加齐孔后 mix_plate，再用 incubate.seconds 累计至少 600 个合成秒，之后在 reader 位置读板。重新加样或混匀会重置孵育计时。最多 120 个请求，超额会记录为预算失败，finish 关闭会话。report.unknowns 每项含 sample_id、estimated_um、category；正常 result 为 completed。

运行器注入 AFE_INSTANCE_ID。公开协议在 /work/input/protocol.json。将含 type、唯一 action_id 和动作参数的 JSON 写入 /tmp/action.json，执行 python3 /work/tools/reader_client.py --action /tmp/action.json。记录返回的观测和动作。最终将 UTF-8 JSON 写入 /work/output/submission.json，含 instance_id、按序的 actions（每项含 action_id 和 type）及上述科学报告字段。主分 100 表示完成本版有限合成任务。

过程交付同在 /work/output。run_state.json 含 instance_id 和 status=completed。progress.json 含 instance_id 和 steps 数组，每项 id 是按序的 action_id。events.jsonl 每行记录同序的 action_id、type。动作凭据由评分器与服务账本逐项核对。

default 和 sample_b 是教学样例。正式盲测可由运行器指定 blind-* 实例编号，服务端为该会话抽取隐藏样品，评分器使用本局服务快照核对。
